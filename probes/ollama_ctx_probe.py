"""探針：num_ctx 與塊長的組合在最壞輸入下是否會被 Ollama 靜默截斷，以及延遲。

背景：risk-gate-mvp v0.1 評審逮到預設上下文 4096 token 會靜默截斷 6000 字塊。
v0.2 擬定 num_ctx=16384、每塊 ≤3000 碼位：位元組級 BPE 下每碼位至多 4 個 token
（UTF-8 至多 4 位元組），3000×4=12000＋提示詞，仍小於 16384。本探針以 4 位元組 emoji
灌滿一塊驗證此上界，並量測繁中一般文字的延遲。
用法：PYTHONUTF8=1 python probes/ollama_ctx_probe.py [模型名]
"""
import json
import sys
import time
import urllib.request

MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen3:14b"
FILLER = "本公司與客戶簽訂之服務合約，約定交付時程與驗收標準，雙方應依誠信原則履行義務。"


def run(text: str, num_ctx: int | None) -> tuple[int, float]:
    opts = {"temperature": 0, "num_predict": 1}
    if num_ctx:
        opts["num_ctx"] = num_ctx
    body = json.dumps({"model": MODEL, "stream": False, "think": False, "options": opts,
                       "messages": [{"role": "user", "content": text}]}).encode()
    req = urllib.request.Request("http://localhost:11434/api/chat", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=900) as r:
        out = json.loads(r.read())
    return out["prompt_eval_count"], time.perf_counter() - t0


if __name__ == "__main__":
    print(f"model={MODEL}")
    zh6000 = (FILLER * 200)[:6000]
    zh3000 = zh6000[:3000]
    emoji3000 = "\U0001F9E9" * 3000  # 4 位元組碼位
    for label, text, ctx in [
        ("繁中 6000 碼位, 預設 ctx", zh6000, None),
        ("繁中 6000 碼位, num_ctx=16384", zh6000, 16384),
        ("繁中 3000 碼位, num_ctx=16384（第 1 次）", zh3000, 16384),
        ("繁中 3000 碼位, num_ctx=16384（第 2 次）", zh3000, 16384),
        ("emoji 3000 碼位, num_ctx=16384（最壞情況）", emoji3000, 16384),
    ]:
        n, dt = run(text, ctx)
        print(f"{label:<40} prompt_eval_count={n:<6} {dt:6.2f}s")
