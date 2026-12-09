"""探針：本機回答以 num_ctx 8192、不設 num_predict 時，長思考把上下文用完後 Ollama 的行為（done_reason、eval_count、是否仍回答原題）。
合成題目；只連隔離 127.0.0.1:11435（OLLAMA_NO_CLOUD=1）。用法：python ollama_answer_budget_probe.py 模型 num_ctx"""
import json, sys, time, httpx
model, ctx = sys.argv[1], int(sys.argv[2])
c = httpx.Client(base_url="http://127.0.0.1:11435", timeout=1800, trust_env=False)
q = ("請列出 1 到 400 之間所有質數，逐一說明你如何檢查每個數是否為質數，最後回答：總共有幾個？"
     "最後一行只寫「答案：<數字>」。")
t = time.monotonic()
d = c.post("/api/chat", json={"model": model, "messages": [{"role": "user", "content": q}], "stream": False,
                             "keep_alive": "10m", "options": {"num_ctx": ctx}}).json()
m = d.get("message", {})
print(json.dumps({"model": model, "num_ctx": ctx, "seconds": round(time.monotonic() - t, 1),
                  "done_reason": d.get("done_reason"), "prompt_eval_count": d.get("prompt_eval_count"),
                  "eval_count": d.get("eval_count"), "thinking_chars": len(m.get("thinking") or ""),
                  "content_chars": len(m.get("content") or ""), "content_tail": (m.get("content") or "")[-120:]},
                 ensure_ascii=False))
c.post("/api/generate", json={"model": model, "keep_alive": 0})
