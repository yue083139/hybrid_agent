"""探針（用法：python ollama_footprint_probe.py [模型，預設 qwen3:4b]）： 在不同 num_ctx 下的 VRAM、分類／偵測提示詞開銷、最壞輸入 token 數、冷載入時間。
只用合成文字；只連隔離的 127.0.0.1:11435（OLLAMA_NO_CLOUD=1）。"""

import json
import time

import httpx

from hybrid_gateway.classifier_prompt import OUTPUT_SCHEMA, build_request
from hybrid_gateway.injection_guard import DETECT_SCHEMA, build_detect_request

BASE = "http://127.0.0.1:11435"
import sys
MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen3:4b"
c = httpx.Client(base_url=BASE, timeout=300, trust_env=False)


def call(messages, schema, ctx, keep_alive=-1):
    t = time.monotonic()
    r = c.post("/api/chat", json={"model": MODEL, "messages": messages, "format": schema, "stream": False,
                                  "think": False, "keep_alive": keep_alive,
                                  "options": {"temperature": 0, "num_ctx": ctx}})
    r.raise_for_status()
    d = r.json()
    return d.get("prompt_eval_count"), round(time.monotonic() - t, 2), d.get("load_duration", 0) / 1e9


def unload():
    c.post("/api/generate", json={"model": MODEL, "keep_alive": 0}).raise_for_status()
    for _ in range(60):
        if not c.get("/api/ps").json().get("models"):
            return
        time.sleep(0.5)


def vram():
    m = c.get("/api/ps").json()["models"]
    return [(x["name"], round(x["size_vram"] / 2**30, 2), x.get("context_length")) for x in m]


out = {}
emoji = lambda n: "\U0001F600" * n
zh = lambda n: ("合成測試文字甲乙丙丁" * (n // 10 + 1))[:n]

for ctx in (16384, 8192, 4096):
    unload()
    cls = build_request("短")
    count, secs, load = call(cls.messages, OUTPUT_SCHEMA, ctx)
    out[f"ctx{ctx}"] = {"vram_gib": vram(), "cold_total_s": secs, "load_s": round(load, 2),
                        "classifier_overhead_tokens": count}
    det = build_detect_request("短")
    out[f"ctx{ctx}"]["detector_overhead_tokens"] = call(det.messages, DETECT_SCHEMA, ctx)[0]
    _, warm, _ = call(build_request("短").messages, OUTPUT_SCHEMA, ctx)
    out[f"ctx{ctx}"]["warm_total_s"] = warm

for n in (1500, 1800, 3000):
    out[f"emoji{n}_tokens_ctx16384"] = call(build_request(emoji(n)).messages, OUTPUT_SCHEMA, 16384)[0]
    out[f"zh{n}_tokens_ctx16384"] = call(build_request(zh(n)).messages, OUTPUT_SCHEMA, 16384)[0]

print(json.dumps(out, ensure_ascii=False, indent=1))
unload()
