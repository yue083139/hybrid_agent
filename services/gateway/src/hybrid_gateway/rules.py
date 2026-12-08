"""確定性辨識與請求內遮罩；格式命中不因身分識別碼檢核失敗而放行。"""

import re

from hybrid_gateway.models import Span

PATTERNS = {
    "TW_NATIONAL_ID": r"(?<![A-Za-z0-9])[A-Z][1289][0-9]{8}(?![A-Za-z0-9])",
    "MOBILE_PHONE": (
        r"(?<![0-9])(?:09[0-9]{2}[- ]?[0-9]{3}[- ]?[0-9]{3}|"
        r"\+886[- ]?9[0-9]{2}[- ]?[0-9]{3}[- ]?[0-9]{3})(?![0-9])"
    ),
    "EMAIL": r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}",
    "CREDIT_CARD": r"(?<![0-9])(?:[0-9][ -]?){12,18}[0-9](?![ -]?[0-9])",
    "TAX_ID": r"(?<![0-9])[0-9]{8}(?![0-9])",
    "API_KEY": (
        r"sk-[A-Za-z0-9_-]{20,}|AKIA[A-Z0-9]{16}|AIza[A-Za-z0-9_-]{35}|"
        r"gh[pousr]_[A-Za-z0-9]{20,}|"
        # 覆寫時只遮得到片段，私鑰必須整塊到結尾標記（缺結尾則到全文末），否則本體以原文出境。
        r"(?s:-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----.*?(?:-----END (?:[A-Z]+ )?PRIVATE KEY-----|\Z))"
    ),
    "PASSWORD": r"(?i)(?:password|passwd|pwd|密碼)\s*[:=：]\s*[^\r\n]+",
}
COMPILED = {kind: re.compile(pattern) for kind, pattern in PATTERNS.items()}


def luhn(value: str) -> bool:
    digits = [int(c) for c in value if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, digit in enumerate(reversed(digits)):
        doubled = digit * 2 if i % 2 else digit
        total += doubled - 9 if doubled > 9 else doubled
    return total % 10 == 0


def checksum_valid(value: str) -> bool:
    codes = dict(zip("ABCDEFGHJKLMNPQRSTUVXYWZIO", range(10, 36), strict=True))
    code = codes.get(value[0], 0)
    return (
        code // 10
        + code % 10 * 9
        + sum(int(c) * w for c, w in zip(value[1:], [8, 7, 6, 5, 4, 3, 2, 1, 1], strict=True))
    ) % 10 == 0


def recognize(text: str) -> list[Span]:
    found = []
    for kind, pattern in COMPILED.items():
        for match in pattern.finditer(text):
            if kind == "CREDIT_CARD" and not luhn(match.group()):
                continue
            if kind == "TAX_ID" and not re.search(
                r"統編|統一編號", text[max(0, match.start() - 10) : match.start()]
            ):
                continue
            found.append(Span(start=match.start(), end=match.end(), type=kind))
    merged = []
    for span in sorted(found, key=lambda s: (s.start, -s.end)):
        if merged and span.start < merged[-1].end:
            previous = merged[-1]
            kind = span.type if span.type in {"API_KEY", "PASSWORD"} else previous.type
            merged[-1] = Span(start=previous.start, end=max(previous.end, span.end), type=kind)
        else:
            merged.append(span)
    return merged


def mask(text: str, spans: list[Span], reserved: str = "") -> tuple[str, dict[str, str]]:
    """reserved＝同一則請求另一段會出境或被還原的文字，占位符編號同時避開它（custom-instructions D5）。"""
    mapping: dict[str, str] = {}
    numbers: dict[str, str] = {}
    cursor = 0
    pieces = []
    counter = 1
    for span in spans:
        value = text[span.start : span.end]
        if value not in numbers:
            while f"〔遮罩_{counter}〕" in text or f"〔遮罩_{counter}〕" in reserved:
                counter += 1
            placeholder = f"〔遮罩_{counter}〕"
            numbers[value] = placeholder
            mapping[placeholder] = value
            counter += 1
        pieces.extend([text[cursor : span.start], numbers[value]])
        cursor = span.end
    return "".join([*pieces, text[cursor:]]), mapping


def restore(text: str, mapping: dict[str, str]) -> str:
    # 單次替換避免還原出的原文再被解讀成另一個占位符。
    return re.sub(r"〔遮罩_[0-9]+〕", lambda m: mapping.get(m.group(), m.group()), text)
