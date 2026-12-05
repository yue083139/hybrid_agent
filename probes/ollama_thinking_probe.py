"""本機 Ollama 思考欄位探針：比較 think 為 false／未帶／true 時推理落在哪個欄位。

只用合成問題；需要 `ollama serve`（停用雲端）。用法：python probes/ollama_thinking_probe.py [MODEL]
"""

import sys

import httpx

BASE = "http://127.0.0.1:11434"
MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen3:4b"
PROMPT = "請用一句話說明什麼是彩虹。"


def chat(model, think):
    body = {
        "model": model,
        "stream": False,
        "keep_alive": -1,
        "options": {"num_ctx": 16384},
        "messages": [{"role": "user", "content": PROMPT}],
    }
    if think is not None:
        body["think"] = think
    return httpx.post(BASE + "/api/chat", json=body, timeout=300, trust_env=False)


def main():
    print("version", httpx.get(BASE + "/api/version", trust_env=False).json())
    print("status", httpx.get(BASE + "/api/status", trust_env=False).json())
    show = httpx.post(BASE + "/api/show", json={"model": MODEL}, trust_env=False).json()
    print("capabilities", MODEL, show.get("capabilities"))
    for think in (False, None, True):
        message = chat(MODEL, think).json()["message"]
        thinking = message.get("thinking") or ""
        print(f"think={think!r}: thinking_chars={len(thinking)} content_chars={len(message['content'])}")
        # 只記字數：模型輸出可能含簡體字，原文不入庫（gate-zh-hant）。
    response = httpx.post(
        BASE + "/api/chat",
        json={"model": "bge-m3", "stream": False, "think": True, "messages": [{"role": "user", "content": PROMPT}]},
        timeout=60,
        trust_env=False,
    )
    print("non-thinking model think=True:", response.status_code, response.text[:120])


if __name__ == "__main__":
    main()
