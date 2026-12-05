"""僅提供高危訊號；未命中不能當成安全判定。"""

import re

PATTERNS = {
    "CONTRACT": (
        r"合約|協議|契約|條款|報價|contract|agreement|clause|quotation",
        r"(?:單價|付款|罰款|違約|採購|交付|price|payment|penalty|royalty|deliver)"
        r"[^。\n]{0,100}[0-9零一二三四五六七八九十百千萬億]",
    ),
    "COMPANY_CONFIDENTIAL": (
        r"未公開|尚未公開|不得外傳|機密|內部|unreleased|confidential|internal|not.public|not.yet.announced",
        r"財務|營收|客戶名單|產品|路線圖|時程|策略|供應商|原始碼|revenue|customer.list|"
        r"product|roadmap|schedule|strategy|supplier|source.code",
    ),
    "PII": (
        r"客戶|姓名|會員|患者|病患|員工|customer|patient|employee|name",
        r"(?:帳號|account)[^。\n]{0,20}[0-9][0-9 -]{5,}"
        r"|(?:住在|住址|地址|address|lives.at)[^。\n]{3,100}(?:號|路|巷|街|street|road|avenue|lane)"
        r"|(?:診斷為|病歷記載|diagnosed.with|diagnosis.of)\s*"
        r"(?:糖尿病|高血壓|氣喘|肺炎|癌症|diabetes|hypertension|asthma|pneumonia|cancer)"
        r"|(?:薪資|salary)\s*(?:每月|每年|為|是|of|:|：)?\s*"
        r"[0-9零一二三四五六七八九十百千萬億,.]+\s*(?:元|USD|NTD|dollars)",
    ),
}


def semantic_hits(masked: str) -> list[tuple[str, int, int]]:
    """每個命中類別的全部錨點位置（遮罩後文字的碼位）；只供標示，不改判定口徑。"""
    result = []
    for category, (anchor, detail) in PATTERNS.items():
        for match in re.finditer(anchor, masked, re.IGNORECASE):
            context = masked[max(0, match.start() - 160) : match.end() + 160]
            if re.search(detail, context, re.IGNORECASE):
                result.append((category, match.start(), match.end()))
    return result


def semantic_signals(masked: str) -> list[str]:
    return list(dict.fromkeys(category for category, _, _ in semantic_hits(masked)))
