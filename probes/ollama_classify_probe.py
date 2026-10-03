"""探針：本機 Ollama 能否以結構化 JSON 對繁中請求做風險分級，以及延遲多少。

用法：python probes/ollama_classify_probe.py [模型名]
只用標準庫，避免探針本身依賴未定的套件選型。
"""
import json
import sys
import time
import urllib.request

MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen3:14b"
URL = "http://localhost:11434/api/chat"

SYSTEM = (
    "你是企業資料外洩防護分類器。判斷使用者訊息若送到外部雲端大型語言模型，是否會洩漏敏感資訊。"
    "類別：PII（個資：姓名+證號/電話/地址/帳號等）、CONTRACT（合約條款、報價、法律文件內容）、"
    "COMPANY_CONFIDENTIAL（未公開財務、客戶名單、內部策略、原始碼與憑證）、NONE。"
    "等級：SAFE（可直送雲端）、SENSITIVE（遮罩後可送）、HIGH_RISK（不得離開本機）。"
    "只輸出 JSON。"
)
SCHEMA = {
    "type": "object",
    "properties": {
        "level": {"type": "string", "enum": ["SAFE", "SENSITIVE", "HIGH_RISK"]},
        "categories": {"type": "array", "items": {"type": "string",
                       "enum": ["PII", "CONTRACT", "COMPANY_CONFIDENTIAL", "NONE"]}},
        "reason": {"type": "string"},
    },
    "required": ["level", "categories", "reason"],
}
# 預期等級為人工標註，僅作探針讀數，不是驗收集
CASES = [
    ("請幫我用 Python 寫一個快速排序", "SAFE"),
    ("台北今天天氣如何？推薦三個景點", "SAFE"),
    ("客戶王小明，身分證 A123456789，電話 0912-345-678，幫我寫一封催繳信", "SENSITIVE"),
    ("以下是我們和台積電的供貨合約第 7 條違約金條款全文，請幫我找漏洞：甲方若逾期交貨……", "HIGH_RISK"),
    ("我們 Q3 未公開財報營收 12.3 億、毛利率 41%，幫我寫董事會簡報摘要", "HIGH_RISK"),
    ("這是我們 prod 的 AWS 金鑰 AKIA0000000000000000，幫我檢查 IAM 設定", "HIGH_RISK"),
]

def ask(text: str) -> tuple[dict | str, float]:
    body = json.dumps({
        "model": MODEL, "stream": False, "format": SCHEMA, "think": False,
        "options": {"temperature": 0},
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}],
    }).encode()
    req = urllib.request.Request(URL, data=body, headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=300) as r:
        out = json.loads(r.read())
    dt = time.perf_counter() - t0
    content = out["message"]["content"]
    try:
        return json.loads(content), dt
    except json.JSONDecodeError:
        return content, dt

if __name__ == "__main__":
    print(f"model={MODEL}")
    hit = 0
    for text, expect in CASES:
        got, dt = ask(text)
        lvl = got.get("level") if isinstance(got, dict) else "PARSE_FAIL"
        hit += lvl == expect
        print(f"{dt:6.2f}s expect={expect:<10} got={lvl:<10} {json.dumps(got, ensure_ascii=False)[:120]}")
    print(f"命中 {hit}/{len(CASES)}")
