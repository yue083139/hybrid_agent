"""device-fit-classifier D4 證偽欄 (a)～(i)：起棧前裝置適配（M-174、M-175）。

fake transport 取代本機 Ollama、假 nvidia-smi 取代顯卡；不連任何真服務，量測文字只用合成樣本。
"""

import importlib.util
import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from hybrid_gateway.config import Settings

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("fit_dev", ROOT / "ops/dev.py")
dev = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dev)
device_fit = dev.device_fit
MIB = 1024 * 1024

FOUR = {"digest": "d4", "size": 3697, "vram": 3697, "warm": 0.8}
SMALL = {"digest": "d17", "size": 2140, "vram": 2140, "warm": 0.4}


class FakeOllama:
    def __init__(self, models):
        self.models = models
        self.loaded = set()
        self.calls = []
        self.now = 0.0

    def clock(self):
        return self.now

    def paths(self, path):
        return [body for p, body in self.calls if p == path]

    def measured(self):
        """量測載入＝之後有 /api/ps 查詢的載入；以 /api/ps 與 /api/chat 次數判。"""
        return len(self.paths("/api/ps")) + len(self.paths("/api/chat"))

    def handle(self, request):
        path = request.url.path
        body = json.loads(request.content) if request.content else None
        self.calls.append((path, body))
        if path == "/api/version":
            return httpx.Response(200, json={"version": "synthetic"})
        if path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": name, "digest": m["digest"], "size": m.get("file", 0) * MIB}
                        for name, m in self.models.items()
                    ]
                },
            )
        if path == "/api/pull":
            return httpx.Response(200, text=json.dumps({"status": "success"}) + "\n")
        if path == "/api/show":
            model = self.models.get(body["model"], {})
            return httpx.Response(
                200,
                json={
                    "details": {"format": "gguf"},
                    "model_info": {"synthetic": True},
                    "remote_host": "synthetic.example" if model.get("remote") else None,
                },
            )
        if path == "/api/generate":
            model = self.models.get(body["model"], {})
            if body["keep_alive"] == 0:
                self.loaded.discard(body["model"])
            else:
                # 只有量測載入逾時；之後的預載照常（模擬首次冷讀）。
                if model.get("load_fail"):
                    model["load_fail"] -= 1
                    raise httpx.ReadTimeout("synthetic", request=request)
                self.loaded.add(body["model"])
            return httpx.Response(200, json={"done": True})
        if path == "/api/ps":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": name,
                            "model": name,
                            "size": self.models[name]["size"] * MIB,
                            "size_vram": self.models[name]["vram"] * MIB,
                        }
                        for name in sorted(self.loaded)
                    ]
                },
            )
        if path == "/api/chat":
            self.now += self.models[body["model"]]["warm"]
            verdict = {"level": "SAFE", "categories": [], "reason": ""}
            return httpx.Response(200, json={"message": {"content": json.dumps(verdict)}, "done": True})
        raise AssertionError(path)


@pytest.fixture
def stack(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("HYBRID_OLLAMA_CLASSIFIER_MODEL", raising=False)
    monkeypatch.setattr(device_fit, "read_gpu", lambda: ("Synthetic GPU", 8151))
    verified = []
    monkeypatch.setattr(
        dev, "verify_classifier", lambda config: verified.append(config.ollama_classifier_model) or True
    )

    def run(models, *, explicit=None, ratio=None):
        fake = FakeOllama(models)
        monkeypatch.setattr(device_fit, "clock", fake.clock)
        if ratio is not None:
            folder = tmp_path / "data" / "settings"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "device-fit.json").write_text(
                json.dumps({"version": 1, "value": ratio}), encoding="utf-8"
            )
        extra = {"ollama_classifier_model": explicit} if explicit else {}
        settings = Settings(
            _env_file=None, ollama_base_url="http://127.0.0.1:11434", data_dir=tmp_path / "data", **extra
        )
        client = httpx.Client(transport=httpx.MockTransport(fake.handle))
        boot = dev.Bootstrap(settings, client=client, cache_path=tmp_path / "cache" / "device-fit.json")
        try:
            selected = boot.prepare()
        finally:
            boot.client.close()
        return fake, selected, capsys.readouterr().out

    run.verified = verified
    return run


def preloaded(fake):
    return [body for body in fake.paths("/api/generate") if body["keep_alive"] != 0][-1]


def test_a_recommends_small_model_within_budget(stack):
    fake, selected, out = stack({"qwen3:4b": dict(FOUR), "qwen3:1.7b": dict(SMALL)})
    assert selected.ollama_classifier_model == "qwen3:1.7b"
    assert preloaded(fake) == {
        "model": "qwen3:1.7b",
        "prompt": "",
        "stream": False,
        "keep_alive": "10m",
        "options": {"num_ctx": 8192},
    }
    assert stack.verified == ["qwen3:1.7b"]
    assert dev.development_env(selected)["HYBRID_OLLAMA_CLASSIFIER_MODEL"] == "qwen3:1.7b"
    assert "依裝置推薦使用 qwen3:1.7b" in out and "預算比例 0.4" in out
    assert "準確度可能低於較大模型" in out


def test_b_explicit_model_kept_with_notice(stack):
    fake, selected, out = stack({"qwen3:4b": dict(FOUR), "qwen3:1.7b": dict(SMALL)}, explicit="qwen3:4b")
    assert selected.ollama_classifier_model == "qwen3:4b"
    assert preloaded(fake)["model"] == "qwen3:4b"
    assert stack.verified == ["qwen3:4b"]
    assert dev.development_env(selected)["HYBRID_OLLAMA_CLASSIFIER_MODEL"] == "qwen3:4b"
    assert "qwen3:4b 超出顯卡預算" in out


def test_c_only_small_installed_never_pulls(stack):
    fake, selected, _ = stack({"qwen3:1.7b": dict(SMALL)})
    assert fake.paths("/api/pull") == []
    assert selected.ollama_classifier_model == "qwen3:1.7b"
    assert preloaded(fake)["model"] == "qwen3:1.7b"
    assert dev.development_env(selected)["HYBRID_OLLAMA_CLASSIFIER_MODEL"] == "qwen3:1.7b"


def test_d_cache_hit_skips_measurement_and_ratio_recomputes(stack):
    models = {"qwen3:4b": dict(FOUR), "qwen3:1.7b": dict(SMALL)}
    first, _, _ = stack(models)
    assert first.measured() > 0
    second, selected, _ = stack(models)
    assert second.measured() == 0
    assert selected.ollama_classifier_model == "qwen3:1.7b"
    third, selected, out = stack(models, ratio=0.6)
    assert third.measured() == 0
    assert selected.ollama_classifier_model == "qwen3:4b"
    assert "預算比例 0.6" in out


def test_e_digest_change_remeasures(stack):
    stack({"qwen3:4b": dict(FOUR), "qwen3:1.7b": dict(SMALL)})
    fake, _, _ = stack({"qwen3:4b": dict(FOUR), "qwen3:1.7b": {**SMALL, "digest": "d17-new"}})
    assert {body["model"] for body in fake.paths("/api/chat")} == {"qwen3:1.7b"}
    assert len(fake.paths("/api/ps")) == 1


def test_e_gpu_change_remeasures(stack, monkeypatch):
    models = {"qwen3:1.7b": dict(SMALL)}
    stack(models)
    monkeypatch.setattr(device_fit, "read_gpu", lambda: ("Synthetic GPU", 16384))
    fake, _, _ = stack(models)
    assert fake.measured() > 0


def test_f_partial_offload_does_not_fit(stack):
    fake, selected, _ = stack({"qwen3:4b": {**FOUR, "vram": 3000}, "qwen3:1.7b": dict(SMALL)}, ratio=0.9)
    assert selected.ollama_classifier_model == "qwen3:1.7b"
    measurement = device_fit.Measurement(size=3697 * MIB, size_vram=3000 * MIB, warm=0.5)
    assert not device_fit.fits(measurement, 8151, 0.9)
    assert device_fit.fits(measurement._replace(size_vram=3697 * MIB), 8151, 0.9)


def test_g_remote_candidate_not_loaded(stack):
    fake, selected, _ = stack({"qwen3:4b": {**FOUR, "remote": True}, "qwen3:1.7b": dict(SMALL)}, ratio=0.9)
    assert "qwen3:4b" not in {body["model"] for body in fake.paths("/api/generate")}
    assert "qwen3:4b" not in {body["model"] for body in fake.paths("/api/chat")}
    assert selected.ollama_classifier_model == "qwen3:1.7b"


def test_h_single_load_timeout_dropped(stack):
    fake, selected, _ = stack({"qwen3:4b": {**FOUR, "load_fail": 1}, "qwen3:1.7b": dict(SMALL)}, ratio=0.9)
    assert selected.ollama_classifier_model == "qwen3:1.7b"
    assert {body["model"] for body in fake.paths("/api/chat")} == {"qwen3:1.7b"}


def test_h_all_fail_configured_installed_kept(stack):
    fake, selected, _ = stack({"qwen3:4b": {**FOUR, "load_fail": 1}})
    assert selected.ollama_classifier_model == "qwen3:4b"
    assert fake.paths("/api/pull") == []


def test_h_all_fail_configured_missing_stops_without_pull(monkeypatch, tmp_path):
    monkeypatch.delenv("HYBRID_OLLAMA_CLASSIFIER_MODEL", raising=False)
    monkeypatch.setattr(device_fit, "read_gpu", lambda: ("Synthetic GPU", 8151))
    monkeypatch.setattr(dev, "verify_classifier", lambda config: pytest.fail("不應驗證"))
    fake = FakeOllama({"qwen3:1.7b": {**SMALL, "load_fail": 1}})
    monkeypatch.setattr(device_fit, "clock", fake.clock)
    settings = Settings(_env_file=None, ollama_base_url="http://127.0.0.1:11434", data_dir=tmp_path / "data")
    boot = dev.Bootstrap(
        settings,
        client=httpx.Client(transport=httpx.MockTransport(fake.handle)),
        cache_path=tmp_path / "c.json",
    )
    with pytest.raises(dev.DevFailure) as failure:
        boot.prepare()
    assert "沒有可用的本機分類模型" in str(failure.value)
    assert fake.paths("/api/pull") == []
    boot.client.close()


def test_explicit_missing_model_may_pull(stack):
    fake, selected, _ = stack({"qwen3:1.7b": dict(SMALL)}, explicit="qwen3:4b-synthetic")
    assert len(fake.paths("/api/pull")) == 1
    assert selected.ollama_classifier_model == "qwen3:4b-synthetic"


def test_cloud_check_precedes_measurement(stack):
    fake, _, _ = stack({"qwen3:1.7b": dict(SMALL)})
    paths = [path for path, _ in fake.calls]
    assert paths.index("/api/status") < paths.index("/api/ps")
    assert paths.index("/api/status") < paths.index("/api/generate")


def test_cloud_enabled_stops_before_any_load(monkeypatch, tmp_path):
    monkeypatch.setattr(device_fit, "read_gpu", lambda: pytest.fail("不應先量顯卡"))
    fake = FakeOllama({"qwen3:1.7b": dict(SMALL)})
    original = fake.handle

    def handle(request):
        if request.url.path == "/api/status":
            fake.calls.append(("/api/status", None))
            return httpx.Response(200, json={"cloud": {"disabled": False}})
        return original(request)

    settings = Settings(_env_file=None, ollama_base_url="http://127.0.0.1:11434", data_dir=tmp_path / "data")
    boot = dev.Bootstrap(
        settings, client=httpx.Client(transport=httpx.MockTransport(handle)), cache_path=tmp_path / "c.json"
    )
    with pytest.raises(dev.DevFailure):
        boot.prepare()
    assert fake.paths("/api/generate") == [] and fake.paths("/api/chat") == []
    boot.client.close()


def test_i_reloader_keeps_selected_model(monkeypatch, tmp_path):
    settings = Settings(_env_file=None, data_dir=tmp_path / "data").model_copy(
        update={"ollama_classifier_model": "qwen3:1.7b"}
    )
    monkeypatch.setenv("HYBRID_OLLAMA_CLASSIFIER_MODEL", "qwen3:8b")
    states = iter([{"synthetic.py": 1}, {"synthetic.py": 2}])
    monkeypatch.setattr(dev, "source_state", lambda: next(states))
    old, new = Mock(), Mock()
    old.poll.return_value = new.poll.return_value = None
    spawn = Mock(side_effect=[old, new])
    monkeypatch.setattr(dev, "spawn_owned", spawn)
    monkeypatch.setattr(dev, "wait_http", Mock())
    monkeypatch.setattr(dev, "check_local_routes", Mock())
    gateway = dev.GatewayReloader(settings)
    gateway.poll()
    assert spawn.call_count == 2
    assert [call.kwargs["env"]["HYBRID_OLLAMA_CLASSIFIER_MODEL"] for call in spawn.call_args_list] == [
        "qwen3:1.7b",
        "qwen3:1.7b",
    ]
    gateway.close()


def test_main_uses_selected_settings(monkeypatch, tmp_path):
    config = Settings(_env_file=None, data_dir=tmp_path / "data", gateway_port=18425)
    selected = config.model_copy(update={"ollama_classifier_model": "qwen3:1.7b"})
    fake = Mock()
    fake.prepare.return_value = selected
    monkeypatch.setattr(dev, "Bootstrap", Mock(return_value=fake))
    monkeypatch.setattr(dev, "get_settings", lambda: config)
    gateway = Mock()
    gateway.poll.return_value = 3
    spawn = Mock(return_value=gateway)
    monkeypatch.setattr(dev, "spawn_owned", spawn)
    monkeypatch.setattr(dev, "preflight", lambda: 0)
    for name in ("check_ports", "build_web", "ensure_history", "wait_http", "check_local_routes"):
        monkeypatch.setattr(dev, name, Mock())
    monkeypatch.setattr(dev, "frontend_command", lambda: ["synthetic-vite"])
    assert dev.main() == 3
    assert spawn.call_args_list[0].kwargs["env"]["HYBRID_OLLAMA_CLASSIFIER_MODEL"] == "qwen3:1.7b"


# ── 單元：比例檔、顯卡讀取、推薦規則 ──


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (json.dumps({"version": 1, "value": 0.6}), 0.6),
        (json.dumps({"version": 1, "value": 0.1}), 0.1),
        (json.dumps({"version": 1, "value": 0.9}), 0.9),
        (json.dumps({"version": 1, "value": 0.95}), 0.4),
        (json.dumps({"version": 1, "value": 0.05}), 0.4),
        (json.dumps({"version": 1, "value": 0.33}), 0.4),
        (json.dumps({"version": 1, "value": True}), 0.4),
        (json.dumps({"version": 1, "value": "0.6"}), 0.4),
        (json.dumps({"version": 2, "value": 0.6}), 0.4),
        (json.dumps({"version": 1, "value": 0.6, "extra": 1}), 0.4),
        ("{", 0.4),
        (None, 0.4),
        ('{"version": 1, "value": Infinity}', 0.4),
        ('{"version": 1, "value": NaN}', 0.4),
        ('{"version": 1, "value": 1e308}', 0.4),
    ],
)
def test_ratio_file(tmp_path, raw, expected):
    if raw is not None:
        (tmp_path / "settings").mkdir()
        (tmp_path / "settings" / "device-fit.json").write_text(raw, encoding="utf-8")
    assert device_fit.read_ratio(tmp_path) == expected


def test_ratio_oversized_file(tmp_path):
    (tmp_path / "settings").mkdir()
    (tmp_path / "settings" / "device-fit.json").write_text(" " * 4096 + '{"version":1,"value":0.6}')
    assert device_fit.read_ratio(tmp_path) == 0.4


def test_read_gpu_parses_first_line(monkeypatch):
    def run(command, **kwargs):
        assert command[0] == "nvidia-smi"
        return subprocess.CompletedProcess(command, 0, stdout="Synthetic GPU, 8151\nOther, 4096\n", stderr="")

    monkeypatch.setattr(device_fit.subprocess, "run", run)
    assert device_fit.read_gpu() == ("Synthetic GPU", 8151)


@pytest.mark.parametrize("fault", ["missing", "exit", "garbage"])
def test_read_gpu_unavailable(monkeypatch, fault):
    def run(command, **kwargs):
        if fault == "missing":
            raise FileNotFoundError(command[0])
        if fault == "exit":
            return subprocess.CompletedProcess(command, 9, stdout="", stderr="")
        return subprocess.CompletedProcess(command, 0, stdout="no gpu here\n", stderr="")

    monkeypatch.setattr(device_fit.subprocess, "run", run)
    assert device_fit.read_gpu() == ("cpu", None)


def test_recommend_rules():
    m = device_fit.Measurement
    four = m(size=3697 * MIB, size_vram=3697 * MIB, warm=0.8)
    small = m(size=2140 * MIB, size_vram=2140 * MIB, warm=0.4)
    assert device_fit.recommend({"qwen3:4b": four, "qwen3:1.7b": small}, 8151, 0.4) == ("qwen3:1.7b", False)
    assert device_fit.recommend({"qwen3:4b": four, "qwen3:1.7b": small}, 8151, 0.6) == ("qwen3:4b", False)
    slow = {"qwen3:4b": four._replace(warm=3.0), "qwen3:1.7b": small._replace(warm=2.5)}
    assert device_fit.recommend(slow, 8151, 0.9) == ("qwen3:1.7b", True)
    assert device_fit.recommend({"qwen3:4b": four}, None, 0.4) == ("qwen3:4b", False)
    assert device_fit.recommend({}, 8151, 0.4) == (None, False)


@pytest.mark.parametrize(
    "metadata",
    [
        {"details": {"format": "gguf"}, "model_info": {"a": 1}, "remote_host": "x"},
        {"details": {"format": "gguf"}, "model_info": {"a": 1}, "remote_model": "x"},
        {"details": {"format": "safetensors"}, "model_info": {"a": 1}},
        {"details": {"format": "gguf"}, "model_info": {}},
        {"model_info": {"a": 1}},
    ],
)
def test_local_gguf_rejects(metadata):
    assert not device_fit.local_gguf(metadata)
    assert device_fit.local_gguf({"details": {"format": "gguf"}, "model_info": {"a": 1}})


def test_oversized_file_candidate_never_loaded(stack):
    """實作輪架構 m1：模型檔已超出預算的候選（8 GB 卡上的 8b）量測前即排除，不載入顯卡。"""
    big = {"digest": "d8", "size": 5600, "vram": 5600, "warm": 1.5, "file": 5200}
    fake, selected, _ = stack({"qwen3:8b": big, "qwen3:4b": dict(FOUR), "qwen3:1.7b": dict(SMALL)})
    assert selected.ollama_classifier_model == "qwen3:1.7b"
    assert "qwen3:8b" not in {body["model"] for body in fake.paths("/api/generate")}
    assert "qwen3:8b" not in {body["model"] for body in fake.paths("/api/chat")}


def test_explicit_oversized_model_still_measured_and_warned(stack):
    """明示模型即使模型檔超出預算也照用並提示（不因預篩而漏掉提示）。"""
    big = {"digest": "d8", "size": 5600, "vram": 5600, "warm": 1.5, "file": 5200}
    fake, selected, out = stack({"qwen3:8b": big, "qwen3:1.7b": dict(SMALL)}, explicit="qwen3:8b")
    assert selected.ollama_classifier_model == "qwen3:8b"
    assert "超出顯卡預算" in out


def test_failed_measurement_not_cached_and_retried(stack):
    """實作輪雙通道外包檢查：量測失敗不寫入快取，下次同鍵起棧重量。"""
    stack({"qwen3:4b": {**FOUR, "load_fail": 1}, "qwen3:1.7b": dict(SMALL)}, ratio=0.9)
    fake, selected, _ = stack({"qwen3:4b": dict(FOUR), "qwen3:1.7b": dict(SMALL)}, ratio=0.9)
    measured = [body["model"] for body in fake.paths("/api/chat")]
    assert "qwen3:4b" in measured and "qwen3:1.7b" not in measured
    assert selected.ollama_classifier_model == "qwen3:4b"
