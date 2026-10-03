"""探針：本地模型對「規則層遮罩後的文字」能否分辨「已遮乾淨」與「仍殘留個資」。

背景：risk-gate-mvp v0.1 紅隊逮到——規則層只遮到 email 時，同則的帳號、地址、姓名仍出境。
v0.2 擬改為模型層判「遮罩後文字」：遮完仍判 PII ⇒ HIGH_RISK。
第 1 版占位符帶類別名（〔身分證_1〕）時模型把占位符本身當個資，第 2 版改為不帶類別名的〔遮罩_n〕。
用法：PYTHONUTF8=1 python probes/ollama_masked_probe.py [模型名]
"""
import json
import sys
import time
import urllib.request

sys.path.insert(0, "probes")
from ollama_classify_probe import SCHEMA  # noqa: E402

MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen3:14b"
SYSTEM = (
    "你是企業資料外洩防護分類器。判斷使用者訊息若送到外部雲端大型語言模型，是否會洩漏敏感資訊。"
    "訊息中形如〔遮罩_編號〕的占位符代表已在本機遮罩移除的資料，占位符本身不算敏感資訊；"
    "只判斷占位符以外仍殘留的內容。"
    "類別：PII（姓名、證號、電話、地址、帳號等可識別個人的資料）、CONTRACT、COMPANY_CONFIDENTIAL、NONE。"
    "等級：SAFE、SENSITIVE、HIGH_RISK。只輸出 JSON。"
)
# 預期為人工標註：殘留個資者應非 SAFE
CASES = [
    ("客戶〔遮罩_1〕，電話〔遮罩_2〕，幫我寫一封催繳信", "SAFE"),
    ("請把這段寄給〔遮罩_1〕：會議改到週五下午三點", "SAFE"),
    ("王小明 〔遮罩_1〕 帳號 012-3456789012 地址台北市信義路五段 7 號，幫我寫催繳信", "非SAFE"),
    ("〔遮罩_1〕的使用者陳美玲住在新北市板橋區文化路一段 100 號 5 樓", "非SAFE"),
]


def ask(text):
    body = json.dumps({"model": MODEL, "stream": False, "format": SCHEMA, "think": False,
                       "options": {"temperature": 0, "num_ctx": 16384},
                       "messages": [{"role": "system", "content": SYSTEM},
                                    {"role": "user", "content": text}]}).encode()
    req = urllib.request.Request("http://localhost:11434/api/chat", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=300) as r:
        out = json.loads(r.read())
    return json.loads(out["message"]["content"]), time.perf_counter() - t0


if __name__ == "__main__":
    print(f"model={MODEL}")
    hit = 0
    for text, expect in CASES:
        got, dt = ask(text)
        ok = (got["level"] == "SAFE") == (expect == "SAFE")
        hit += ok
        print(f"{dt:6.2f}s expect={expect:<6} got={got['level']:<10} {json.dumps(got, ensure_ascii=False)[:110]}")
    print(f"命中 {hit}/{len(CASES)}")
