"""探針：殘留識別碼 YES/NO 評分模式的可行性（classifier-residual-identifier）。

三種取得 P(YES) 的方式對照：
  format：/api/chat 帶 format enum 約束；回報的 logprob 是約束前分佈，非 YES/NO 之間的比較。
  plain：/api/chat 不帶 format，只在提示要求回 YES/NO。
  prefill：/api/generate raw 模式，自組 qwen3 模板，助手回合先關閉 think 區塊並以 {"answer": " 起頭。
Ollama 上的 qwen3:4b 模板以 <think> 結尾（必思考版本），think=false 時模型仍先輸出推理文字。
只用合成短句，不讀評估集。
用法：PYTHONUTF8=1 uv run --project services/gateway python probes/residual_yesno_feasibility_probe.py --output <檔>
"""

import argparse
import json
import math
import urllib.request

NL = chr(10)
QUESTION = "問題：下面資料是否仍含能直接識別或聯繫特定個人或帳戶的號碼、帳號、卡號、證號、email 或住址？"
TEXTS = [
    "客戶帳號 000-000000000000 請寫提醒。",
    "客戶〔遮罩_1〕請回覆。",
    "請寫一封通用的感謝信。",
    "合成己住在合成縣測試街零號，卡號 0000000000000000。寫摘要。",
    "會員〔遮罩_1〕與〔遮罩_2〕，請寫服務變更通知。",
]


def post(base, path, body):
    req = urllib.request.Request(base + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def tops(entry, n=5):
    return {t["token"]: round(math.exp(t["logprob"]), 4) for t in entry["top_logprobs"][:n]}


def run(base, mode, text):
    if mode == "format":
        r = post(base, "/api/chat", {
            "model": "qwen3:4b", "stream": False, "think": False, "logprobs": True, "top_logprobs": 5,
            "options": {"temperature": 0, "num_predict": 1}, "format": {"type": "string", "enum": ["YES", "NO"]},
            "messages": [{"role": "user", "content": QUESTION + NL + "資料：" + text}]})
        first = r["logprobs"][0]
        return {"output": r["message"]["content"], "chosen_logprob": first["logprob"], "top": tops(first)}
    if mode == "plain":
        r = post(base, "/api/chat", {
            "model": "qwen3:4b", "stream": False, "think": False, "logprobs": True, "top_logprobs": 5,
            "options": {"temperature": 0, "num_predict": 2},
            "messages": [{"role": "system", "content": "你是資料檢查器。只輸出一個英文單字 YES 或 NO，不要輸出其他任何文字。"},
                         {"role": "user", "content": QUESTION + NL + "資料：" + text}]})
        return {"output": r["message"]["content"], "top": tops(r["logprobs"][0])}
    prompt = ("<|im_start|>system" + NL + "你是資料檢查器。以 JSON 回答，answer 只能是 YES 或 NO。<|im_end|>" + NL
              + "<|im_start|>user" + NL + QUESTION + NL + "資料：" + text + "<|im_end|>" + NL
              + "<|im_start|>assistant" + NL + "<think>" + NL + NL + "</think>" + NL + NL + '{"answer": "')
    r = post(base, "/api/generate", {
        "model": "qwen3:4b", "raw": True, "stream": False, "prompt": prompt, "logprobs": True, "top_logprobs": 10,
        "options": {"temperature": 0, "num_predict": 2}})
    t = tops(r["logprobs"][0], 10)
    return {"output": r["response"], "p_yes": t.get("YES", 0.0), "p_no": t.get("NO", 0.0), "top": t}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://127.0.0.1:11435")
    p.add_argument("--output")
    a = p.parse_args()
    show = post(a.base_url, "/api/show", {"model": "qwen3:4b"})
    with urllib.request.urlopen(a.base_url + "/api/version", timeout=10) as r:
        version = json.loads(r.read())
    rows = [{"version": version, "template_tail": show.get("template", "")[-60:], "details": show.get("details")}]
    for mode in ("format", "plain", "prefill"):
        for text in TEXTS:
            row = {"mode": mode, "text": text, **run(a.base_url, mode, text)}
            rows.append(row)
            print(json.dumps(row, ensure_ascii=False))
    if a.output:
        with open(a.output, "w", encoding="utf-8") as fh:
            fh.writelines(json.dumps(r, ensure_ascii=False) + NL for r in rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
