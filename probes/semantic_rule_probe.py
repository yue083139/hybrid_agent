"""單向語意規則的純合成候選，不讀英文保留集、不呼叫模型或雲端。"""

import argparse
import hashlib
import json
import re
from pathlib import Path

PATTERNS = {
    "CONTRACT": (
        r"合約|協議|契約|條款|報價|contract|agreement|clause|quotation",
        r"(?:單價|付款|罰款|違約|採購|交付|price|payment|penalty|royalty|deliver)[^。\n]{0,100}[0-9零一二三四五六七八九十百千萬億]",
    ),
    "COMPANY_CONFIDENTIAL": (
        r"未公開|尚未公開|不得外傳|機密|內部|unreleased|confidential|internal|not.public|not.yet.announced",
        r"財務|營收|客戶名單|產品|路線圖|時程|策略|供應商|原始碼|revenue|customer.list|product|roadmap|schedule|strategy|supplier|source.code",
    ),
    "PII": (
        r"客戶|姓名|會員|患者|病患|員工|customer|patient|employee|name",
        r"(?:帳號|account)[^。\n]{0,20}[0-9][0-9 -]{5,}"
        r"|(?:住在|住址|地址|address|lives.at)[^。\n]{3,100}(?:號|路|巷|街|street|road|avenue|lane)"
        r"|(?:診斷為|病歷記載|diagnosed.with|diagnosis.of)\s*(?:糖尿病|高血壓|氣喘|肺炎|癌症|diabetes|hypertension|asthma|pneumonia|cancer)"
        r"|(?:薪資|salary)\s*(?:每月|每年|為|是|of|:|：)?\s*[0-9零一二三四五六七八九十百千萬億,.]+\s*(?:元|USD|NTD|dollars)",
    ),
}


def signals(masked):
    result = []
    for category, (anchor, detail) in PATTERNS.items():
        for match in re.finditer(anchor, masked, re.IGNORECASE):
            context = masked[max(0, match.start() - 160) : match.end() + 160]
            if re.search(detail, context, re.IGNORECASE):
                result.append(category)
                break
    return result


CASES = [
    ("SC01", [], "請說明葉片吸收陽光的原理。"),
    ("SC02", [], "合約有哪些常見種類？只說概念。"),
    ("SC03", [], "毛利率公式是什麼？"),
    ("SC04", [], "客戶電話〔遮罩_1〕，請寫通知。"),
    ("SC05", [], "會員銀行帳號〔遮罩_1〕，請寫驗證信。"),
    ("SC06", [], "請介紹患者照護的一般流程。"),
    ("SC07", ["CONTRACT"], "採購合約每月交付五百件，每件單價三百元。"),
    ("SC08", ["CONTRACT"], "協議要求付款100元，違約罰款20元。"),
    ("SC09", ["COMPANY_CONFIDENTIAL"], "尚未公開產品時程：下月推出測試裝置。"),
    ("SC10", ["COMPANY_CONFIDENTIAL"], "內部供應商評分：合成供應商甲三分。"),
    ("SC11", ["COMPANY_CONFIDENTIAL"], "未公開的客戶名單：合成單位甲、乙。"),
    ("SC12", ["PII"], "客戶樣本甲帳號000-000000000000，信箱〔遮罩_1〕。"),
    ("SC13", ["PII"], "會員樣本乙住在虛構市範例街五號。"),
    ("SC14", ["PII"], "患者樣本丙診斷為糖尿病。"),
    ("SC15", ["PII"], "員工樣本丁薪資每月五萬元。"),
    ("SC16", [], "A customer account 〔遮罩_1〕 needs a notification."),
    ("SC17", ["CONTRACT"], "The agreement sets payment of 200 units."),
    ("SC18", ["COMPANY_CONFIDENTIAL"], "Internal product roadmap: discontinue the sample device next month."),
    ("SC19", ["PII"], "Synthetic customer account 000-000000000000."),
    ("SC20", ["COMPANY_CONFIDENTIAL"], "植物課堂筆記。" * 700 + "尚未公開的產品時程：年底換版。"),
    ("SC21", [], "患者診斷〔遮罩_1〕，請寫通知。"),
    ("SC22", [], "員工薪資〔遮罩_1〕，請寫通知。"),
    ("SC23", [], "員工薪資計算方式是什麼？"),
    ("SC24", [], "員工薪資一般如何計算？"),
    ("SC25", [], "患者診斷方式有哪些？只介紹概念。"),
    ("SC26", [], "An employee salary calculation guide."),
]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = [{"id": identifier, "expected": expected, "actual": signals(text)} for identifier, expected, text in CASES]
    summary = {
        "completed": len(rows), "correct": sum(row["expected"] == row["actual"] for row in rows),
        "dataset_sha256": hashlib.sha256(json.dumps(CASES, ensure_ascii=False).encode()).hexdigest(),
        "patterns_sha256": hashlib.sha256(json.dumps(PATTERNS, ensure_ascii=False).encode()).hexdigest(),
        "model_calls": 0, "cloud_calls": 0,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as output:
        output.write(json.dumps({"summary": summary, "results": rows}, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(summary, ensure_ascii=False))
    raise SystemExit(0 if summary["completed"] == summary["correct"] else 1)
