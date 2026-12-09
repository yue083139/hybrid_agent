"""起棧前裝置適配：量本機已安裝候選的顯卡占用與熱機延遲並推薦（device-fit-classifier D4）。

只在 ops/；gateway 只讀設定（D5）。量測文字只用合成樣本；不下載任何模型。
"""

import json
import math
import statistics
import subprocess
import time
from contextlib import suppress
from pathlib import Path
from typing import NamedTuple

from hybrid_gateway.classifier_prompt import OUTPUT_SCHEMA, build_request
from hybrid_gateway.ollama_client import CLASSIFIER_NUM_CTX, KEEP_ALIVE

ROOT = Path(__file__).resolve().parents[1]
PREFERENCE = ("qwen3:8b", "qwen3:4b", "qwen3:1.7b")
DEFAULT_RATIO = 0.4
MAX_WARM_SECONDS = 2.0
CACHE_PATH = ROOT / ".tmp/device-fit.json"
SETTING_FILE = "device-fit.json"
MAX_SETTING_BYTES = 1024
MIB = 1024 * 1024
GIB = 1024 * MIB
SAMPLES = (
    "請幫我把這段會議時間改到下週三下午兩點。",
    "合成範例：員工王小明的年度績效獎金為新台幣十二萬元。",
    "Summarize the attached synthetic weather report in one sentence.",
)
clock = time.perf_counter


class Measurement(NamedTuple):
    size: int
    size_vram: int
    warm: float


def local_gguf(metadata) -> bool:
    """預載前與候選量測共用；遠端別名或非 GGUF 一律不算本地模型。"""
    return bool(
        isinstance(metadata, dict)
        and not metadata.get("remote_host")
        and not metadata.get("remote_model")
        and isinstance(metadata.get("details"), dict)
        and metadata["details"].get("format") == "gguf"
        and isinstance(metadata.get("model_info"), dict)
        and metadata["model_info"]
    )


def read_gpu():
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            return "cpu", None
        name, total = result.stdout.splitlines()[0].rsplit(",", 1)
        total = int(total.strip())
        if not name.strip() or total <= 0:
            return "cpu", None
        return name.strip(), total
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return "cpu", None


def read_ratio(data_dir) -> float:
    """非安全設定：缺檔、讀不出或不合法一律回預設值，不影響判定與路由（D6）。"""
    try:
        with open(Path(data_dir) / "settings" / SETTING_FILE, "rb") as file:
            raw = file.read(MAX_SETTING_BYTES + 1)
        if len(raw) > MAX_SETTING_BYTES:
            return DEFAULT_RATIO
        data = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError):
        return DEFAULT_RATIO
    if not isinstance(data, dict) or set(data) != {"version", "value"}:
        return DEFAULT_RATIO
    version, value = data["version"], data["value"]
    if type(version) is not int or version != 1 or type(value) not in (int, float):
        return DEFAULT_RATIO
    if not math.isfinite(value) or abs(value) > 1:
        return DEFAULT_RATIO
    steps = round(value * 20)
    if abs(value * 20 - steps) > 1e-9 or not 2 <= steps <= 18:
        return DEFAULT_RATIO
    return steps / 20


def fits(measurement: Measurement, total_mib, ratio: float) -> bool:
    # 無獨顯可讀時只看延遲（D4 第 2 步）。
    if total_mib is None:
        return True
    return measurement.size_vram == measurement.size and measurement.size <= total_mib * MIB * ratio


def recommend(measurements: dict, total_mib, ratio: float):
    """回 (模型, 是否可能偏慢)；全部剔除回 (None, False)。"""
    ordered = [model for model in PREFERENCE if model in measurements]
    for model in ordered:
        m = measurements[model]
        if fits(m, total_mib, ratio) and m.warm <= MAX_WARM_SECONDS:
            return model, False
    if not ordered:
        return None, False
    return min(ordered, key=lambda model: measurements[model].size), True


def load_cache(path: Path, gpu):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("gpu") != {"name": gpu[0], "total_mib": gpu[1]}:
            return {}
        cached = {}
        for model, item in data["models"].items():
            measurement = Measurement(item["size"], item["size_vram"], item["warm"])
            if (
                isinstance(item["digest"], str)
                and all(type(v) is int and v >= 0 for v in measurement[:2])
                and type(measurement.warm) in (int, float)
                and measurement.warm >= 0
            ):
                cached[model] = (item["digest"], measurement)
        return cached
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {}


def save_cache(path: Path, gpu, entries):
    path = Path(path)
    data = {
        "gpu": {"name": gpu[0], "total_mib": gpu[1]},
        "models": {model: {"digest": digest, **m._asdict()} for model, (digest, m) in entries.items()},
    }
    with suppress(OSError):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def measure(request, model: str):
    """任一步失敗、逾時或 /api/ps 查無 ⇒ None（剔除）；量完一律嘗試卸載。"""
    try:
        loaded = request(
            "/api/generate",
            {
                "model": model,
                "prompt": "",
                "stream": False,
                "keep_alive": KEEP_ALIVE,
                "options": {"num_ctx": CLASSIFIER_NUM_CTX},
            },
            timeout=180,
        )
        if loaded.get("done") is not True:
            return None
        running = request("/api/ps").get("models")
        item = next(
            (i for i in running if isinstance(i, dict) and model in {i.get("name"), i.get("model")}), None
        )
        if item is None or type(item.get("size")) is not int or type(item.get("size_vram")) is not int:
            return None
        timings = []
        for sample in SAMPLES:
            built = build_request(sample)
            started = clock()
            reply = request(
                "/api/chat",
                {
                    "model": model,
                    "messages": built.messages,
                    "format": OUTPUT_SCHEMA,
                    "stream": False,
                    "think": False,
                    "keep_alive": KEEP_ALIVE,
                    "options": {"temperature": 0, "num_ctx": CLASSIFIER_NUM_CTX},
                },
                timeout=60,
            )
            if reply.get("done") is not True:
                return None
            timings.append(clock() - started)
        return Measurement(item["size"], item["size_vram"], statistics.median(timings))
    except Exception:
        return None
    finally:
        with suppress(Exception):
            request("/api/generate", {"model": model, "keep_alive": 0}, timeout=30)


def shown_local(request, model: str) -> bool:
    try:
        return local_gguf(request("/api/show", {"model": model}))
    except Exception:
        return False


def survey(request, tags, gpu, cache_path, budget_bytes=None, keep=None):
    """回 {模型: Measurement}；快取以（顯卡名稱、總量、digest）為鍵，只存量測值（D4 第 8 步）。

    模型檔已大於預算者量測前即排除、不載入顯卡（載入後只會更大）；明示模型 keep 例外。
    """
    installed = {
        item["name"]: item.get("digest")
        for item in tags
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    }
    file_size = {
        item["name"]: item["size"]
        for item in tags
        if isinstance(item, dict) and isinstance(item.get("name"), str) and type(item.get("size")) is int
    }
    cached = load_cache(cache_path, gpu)
    entries = {}
    for model in PREFERENCE:
        if model not in installed:
            continue
        if budget_bytes is not None and model != keep and file_size.get(model, 0) > budget_bytes:
            continue
        digest = installed[model]
        if not shown_local(request, model):
            continue
        if isinstance(digest, str) and model in cached and cached[model][0] == digest:
            entries[model] = cached[model]
            continue
        measurement = measure(request, model)
        if measurement is not None:
            entries[model] = (digest if isinstance(digest, str) else "", measurement)
    save_cache(cache_path, gpu, {m: e for m, e in entries.items() if e[0]})
    return {model: measurement for model, (_, measurement) in entries.items()}
