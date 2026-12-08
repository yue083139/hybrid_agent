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


def intersects(a, b) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def any_intersect(item, others) -> bool:
    return any(intersects(item, other) for other in others)


def merge_sourced(items):
    merged = []
    for start, end, source in sorted(items, key=lambda i: (i[0], -i[1])):
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end), merged[-1][2])
        else:
            merged.append((start, end, source))
    return merged


@dataclass
class Exposure:
    """一則文字的確定性前處理結果；範圍皆為原文碼位 (start, end, source)。"""

    text: str
    credential: list
    pii: list
    red: list
    yellow: list
    allow: list
    rules_available: bool
    unlocatable: str | None

    def mask_spans(self, *, include_red: bool):
        """送出前遮罩的片段；覆寫時紅色一併遮罩，使紅色只以占位符出境。"""
        from hybrid_gateway.models import Span

        items = [(s.start, s.end, s.type) for s in self.credential + self.pii]
        items += [(a, b, "USER_MASK") for a, b, _ in self.yellow]
        if include_red:
            items += [(a, b, "USER_BLOCK") for a, b, _ in self.red]
        rank = {"API_KEY": 0, "PASSWORD": 0, "USER_BLOCK": 1}
        merged = []
        for start, end, kind in sorted(items, key=lambda i: (i[0], -i[1])):
            if merged and start < merged[-1][1]:
                old = merged[-1]
                keep = min((old[2], kind), key=lambda k: rank.get(k, 2))
                merged[-1] = (old[0], max(old[1], end), keep)
            else:
                merged.append((start, end, kind))
        return [Span(start=a, end=b, type=k) for a, b, k in merged]

    def override_spans(self, mode: str, block_ranges=()):
        """覆寫出境前的遮罩集合（override-three-choices D2、D3）。

        RAW 恰為規則層憑證；MASK_ALL 為憑證、個資、黃色、紅色與本次判定其餘 BLOCK 標示的聯集。
        放行已在前處理中與憑證、紅色、個資互斥；block_ranges 不扣放行（放行不能扣任何 BLOCK 範圍）。
        """
        from hybrid_gateway.models import Span

        if mode == "RAW":
            items = [(s.start, s.end, s.type) for s in self.credential]
        elif mode == "MASK_ALL":
            items = [(s.start, s.end, s.type) for s in self.credential + self.pii]
            items += [(a, b, "USER_MASK") for a, b, _ in self.yellow]
            items += [(a, b, "USER_BLOCK") for a, b, _ in self.red]
            items += [(a, b, "BLOCK_MASKED") for a, b in block_ranges]
        else:
            raise ValueError("未知的覆寫 mode")
        for start, end, _ in items:
            if not 0 <= start < end <= len(self.text):
                raise ValueError("遮罩範圍越界")
        rank = {"API_KEY": 0, "PASSWORD": 0, "USER_BLOCK": 1, "BLOCK_MASKED": 2}
        merged = []
        for start, end, kind in sorted(items, key=lambda i: (i[0], -i[1])):
            if merged and start < merged[-1][1]:
                old = merged[-1]
                keep = min((old[2], kind), key=lambda k: rank.get(k, 3))
                merged[-1] = (old[0], max(old[1], end), keep)
            else:
                merged.append((start, end, kind))
        return [Span(start=a, end=b, type=k) for a, b, k in merged]

    def replace(self, spans, mapping, with_allow: bool) -> tuple[str, list[tuple[int, int]]]:
        """以占位符取代遮罩片段（與送出文字同一組占位符）並視需要取代放行片段；回傳字元到原文範圍的對照。"""
        placeholder = {value: key for key, value in mapping.items()}
        items = [(s.start, s.end, placeholder[self.text[s.start : s.end]]) for s in spans]
        if with_allow:
            counter = 1
            for start, end, _ in sorted(self.allow):
                while f"〔放行_{counter}〕" in self.text:
                    counter += 1
                items.append((start, end, f"〔放行_{counter}〕"))
                counter += 1
        out, index, cursor = [], [], 0
        for start, end, token in sorted(items):
            for position in range(cursor, start):
                out.append(self.text[position])
                index.append((position, position + 1))
            out.append(token)
            index.extend([(start, end)] * len(token))
            cursor = end
        for position in range(cursor, len(self.text)):
            out.append(self.text[position])
            index.append((position, position + 1))
        return "".join(out), index

    def deterministic_highlights(self, mask_spans):
        from hybrid_gateway.models import Highlight

        whole = (0, max(1, len(self.text)))
        found = [
            Highlight(start=s.start, end=s.end, kind="BLOCK", source="CREDENTIAL") for s in self.credential
        ]
        found += [Highlight(start=a, end=b, kind="BLOCK", source=src) for a, b, src in self.red]
        if not self.rules_available:
            found.append(Highlight(start=whole[0], end=whole[1], kind="BLOCK", source="RULES"))
        sources = {(s.start, s.end): "RULE" for s in self.pii}
        sources.update({(a, b): src for a, b, src in self.yellow})
        for span in mask_spans:
            if span.type in CREDENTIAL_TYPES or span.type == "USER_BLOCK":
                continue
            source = sources.get((span.start, span.end), "RULE" if span.type != "USER_MASK" else "MASK_LIST")
            found.append(Highlight(start=span.start, end=span.end, kind="MASK", source=source))
        found += [Highlight(start=a, end=b, kind="ALLOW", source=src) for a, b, src in self.allow]
        return found


def prepare_exposure(text: str, rules: RuleSet, marks=()) -> Exposure:
    from hybrid_gateway.rules import recognize

    spans = recognize(text)
    credential = [s for s in spans if s.type in CREDENTIAL_TYPES]
    pii_all = [s for s in spans if s.type not in CREDENTIAL_TYPES]
    red, list_mask, list_allow, unlocatable = [], [], [], None

    def loose(words, source, bucket):
        nonlocal unlocatable
        for word in words:
            hits, complete = find_loose(text, word)
            bucket.extend((a, b, source) for a, b in hits)
            if not complete:
                unlocatable = unlocatable or source

    # 傳播來的標記字面值存在會話歷史、不在金鑰庫，名單讀不出時照樣套用。
    loose(rules.mark_deny, "USER_MARK", red)
    loose(rules.mark_mask, "USER_MARK", list_mask)
    if rules.available:
        loose(rules.deny, "DENY_LIST", red)
        loose(rules.mask, "MASK_LIST", list_mask)
        list_allow = [(a, b, "ALLOW_LIST") for word in rules.allow for a, b in find_exact(text, word)]
    red += [(m.start, m.end, "USER_MARK") for m in marks if m.action == "BLOCK"]
    mark_mask = [(m.start, m.end, "USER_MARK") for m in marks if m.action == "MASK"]
    mark_allow = [(m.start, m.end, "USER_MARK") for m in marks if m.action == "ALLOW"]
    # 逐則標記優先於名單：放行標記壓過遮罩名單，遮罩標記壓過放行名單。
    yellow = mark_mask + [r for r in list_mask if not any_intersect(r, mark_allow)]
    allow = mark_allow + [r for r in list_allow if not any_intersect(r, mark_mask)]
    blocked = [(s.start, s.end) for s in credential] + [(a, b) for a, b, _ in red]
    allow = [r for r in allow if not any_intersect(r, blocked)]
    pii = [s for s in pii_all if not any(a <= s.start and s.end <= b for a, b, _ in allow)]
    masked = yellow + [(s.start, s.end) for s in pii]
    allow = merge_sourced([r for r in allow if not any_intersect(r, masked)])
    if unlocatable:
        red.append((0, max(1, len(text)), unlocatable))
    return Exposure(text, credential, pii, red, yellow, allow, rules.available, unlocatable)
