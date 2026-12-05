"""名單與逐則標記的確定性前處理；位置一律以原文碼位表示，不呼叫模型。"""

import re
import unicodedata
from dataclasses import dataclass, field

from hybrid_gateway.rules import COMPILED

CREDENTIAL_TYPES = {"API_KEY", "PASSWORD"}


def ignorable(char: str) -> bool:
    # 格式字元與變體選擇符可夾在字詞中間躲過比對（探針 rule_match_normalization_probe）。
    code = ord(char)
    return unicodedata.category(char) == "Cf" or 0xFE00 <= code <= 0xFE0F or 0xE0100 <= code <= 0xE01EF


def clusters(text: str):
    start = 0
    for position in range(1, len(text) + 1):
        if position == len(text) or not (unicodedata.combining(text[position]) or ignorable(text[position])):
            yield start, position
            start = position


def fold(text: str) -> tuple[str, list[tuple[int, int]]]:
    out, index = [], []
    for start, end in clusters(text):
        piece = "".join(c for c in text[start:end] if not ignorable(c))
        piece = unicodedata.normalize("NFKC", piece).casefold()
        out.append(piece)
        index.extend([(start, end)] * len(piece))
    return "".join(out), index


def normalize(text: str) -> str:
    stripped = "".join(c for c in text if not ignorable(c))
    return unicodedata.normalize("NFKC", stripped).casefold()


def find_loose(text: str, needle: str) -> tuple[list[tuple[int, int]], bool]:
    """回傳 (原文範圍, 定位是否完整)；整串命中次數與定位次數不符即不完整。"""
    target = normalize(needle)
    if not target:
        return [], True
    folded, index = fold(text)
    hits, start = [], folded.find(target)
    while start != -1:
        hits.append((index[start][0], index[start + len(target) - 1][1]))
        start = folded.find(target, start + len(target))
    return hits, normalize(text).count(target) == len(hits)


def find_exact(text: str, needle: str) -> list[tuple[int, int]]:
    hits, start = [], text.find(needle)
    while start != -1 and needle:
        hits.append((start, start + len(needle)))
        start = text.find(needle, start + len(needle))
    return hits


def is_credential_shape(text: str) -> bool:
    return any(COMPILED[kind].search(text) for kind in CREDENTIAL_TYPES)


def valid_rule_text(kind: str, text: str) -> bool:
    return (
        kind in {"allow", "mask", "deny"}
        and isinstance(text, str)
        and 2 <= len(text) <= 200
        and not re.search(r"[\r\n]", text)
        and bool(normalize(text).strip())
        and not (kind == "allow" and is_credential_shape(text))
    )


@dataclass(frozen=True)
class RuleSet:
    allow: tuple[str, ...] = ()
    mask: tuple[str, ...] = ()
    deny: tuple[str, ...] = ()
    available: bool = True
    # 會話歷史標記傳播進來的字面值，與名單同口徑比對，但標示來源記為 USER_MARK。
    mark_mask: tuple[str, ...] = field(default=())
    mark_deny: tuple[str, ...] = field(default=())

    @classmethod
    def unavailable(cls):
        return cls(available=False)

    def with_marks(self, mask=(), deny=()):
        return RuleSet(self.allow, self.mask, self.deny, self.available, tuple(mask), tuple(deny))


EMPTY_RULES = RuleSet()
