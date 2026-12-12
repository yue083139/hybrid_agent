"""保留逐則敏感片段，再投影至 JSON 合併；任一異常均禁止出境。

標記字面值傳播到每一列、合併後才核對覆寫、覆寫時排除從未出境的輪次（block-review-rules D7）。
"""

import asyncio
import bisect
import json
from dataclasses import dataclass, field

from hybrid_gateway.conversation_models import ContextUsage
from hybrid_gateway.exposure import EMPTY_RULES, RuleSet, prepare_exposure
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.models import ClassifyResponse, Highlight, Mark, Span
from hybrid_gateway.risk import Decision, OverrideRejected, apply_override, block_ranges, classify
from hybrid_gateway.rules import mask

UNSENT = {"LOCAL", "BLOCK"}
# 名單與標記字面值的紅色來源；整體判定不再比對它們，MASK_ALL 改依逐列標示整列遮罩。
LITERAL_SOURCES = {"USER_MARK", "DENY_LIST"}


@dataclass
class Prepared:
    original: str = field(repr=False)
    decision: Decision = field(repr=False)
    usage: ContextUsage
    current_spans: list[Span]
    current_highlights: list[Highlight] = field(default_factory=list)
    overridden: bool = False
    original_reason: str | None = None


def serialize(rows):
    parts = []
    boundaries = []
    for role, text in rows:
        prefix = ("[" if not parts else ",") + '{"role":' + json.dumps(role) + ',"content":'
        start = sum(map(len, parts)) + len(prefix) + 1
        offsets = [start]
        for character in text:
            offsets.append(offsets[-1] + len(json.dumps(character, ensure_ascii=False)) - 2)
        boundaries.append(offsets)
        parts.append(prefix + json.dumps(text, ensure_ascii=False) + "}")
    return "".join(parts) + "]", boundaries


def completed_turns(conversation):
    return [t for t in conversation.turns if t.status == "completed" and t.result is not None]


CURRENT = ("current", "user")


def current_marks(turn):
    """上下文與傳播讀事後修改的標記；未修改時用送出時的原值（UI4）。"""
    return turn.marks if turn.revised_marks is None else turn.revised_marks


def select_rows(conversation, message, marks=(), *, exclude_unsent=False):
    """回傳 (rows, row_marks, keys, original, boundaries, usage)；keys 為各列識別鍵，助手列不帶標記。"""
    completed = completed_turns(conversation)
    eligible = [t for t in completed if not (exclude_unsent and t.result.route in UNSENT)]
    rows, row_marks, keys = [("user", message)], [list(marks)], [CURRENT]
    included = 0
    original, _ = serialize(rows)
    if len(original) > 12000:
        raise HistoryError("CONTEXT_LIMIT")
    for turn in reversed(eligible[-8:]):
        candidate = [("user", turn.message), ("assistant", turn.result.answer or ""), *rows]
        framed, _ = serialize(candidate)
        if len(framed) > 12000:
            break
        rows = candidate
        row_marks = [list(current_marks(turn)), [], *row_marks]
        keys = [(turn.request_id, "user"), (turn.request_id, "assistant"), *keys]
        included += 1
    original, boundaries = serialize(rows)
    usage = ContextUsage(
        included_turns=included, omitted_turns=len(completed) - included, input_characters=len(original)
    )
    return rows, row_marks, keys, original, boundaries, usage


def select_context(conversation, message, marks=(), *, exclude_unsent=False):
    """回傳 (rows, row_marks, original, boundaries, usage)；助手列不帶標記。"""
    rows, row_marks, _, original, boundaries, usage = select_rows(
        conversation, message, marks, exclude_unsent=exclude_unsent
    )
    return rows, row_marks, original, boundaries, usage


def propagated(conversation, message, marks):
    """全部已完成輪次與當則的遮罩／不出境標記字面值；放行不傳播。"""
    pairs = [(t.message, current_marks(t)) for t in completed_turns(conversation)] + [(message, marks)]

    def pick(action):
        return tuple(
            dict.fromkeys(text[m.start : m.end] for text, ms in pairs for m in ms if m.action == action)
        )

    return pick("MASK"), pick("BLOCK")


def projected_allow(row_marks, boundaries):
    return [
        Mark(start=offsets[m.start], end=offsets[m.end], action="ALLOW")
        for ms, offsets in zip(row_marks, boundaries, strict=True)
        for m in ms
        if m.action == "ALLOW"
    ]


def aggregate_rules(rules):
    """整體 JSON 判定用的名單：名單與標記字面值已在逐列判定以同口徑比對，整體再比只會命中 JSON 框架字
    （`role`、`user`、`content`）造成假高危；放行名單與可用性照舊（context-projection 決策 2）。"""
    return RuleSet(allow=rules.allow, available=rules.available)


def align(span, boundaries):
    """整體判定的命中投到列內容：與各列內容的交集擴到最近碼位邊界（只會遮得更多），全在框架者丟棄。

    整體判定跑在 JSON 上，正則可能從 `\n` 的 `n` 起算或一路吃到 JSON 結尾；修正前一律拋例外使整則
    判高危且覆寫重算失敗（context-projection 決策 1）。"""
    aligned = []
    for offsets in boundaries:
        start, end = max(span.start, offsets[0]), min(span.end, offsets[-1])
        if start >= end:
            continue
        start = offsets[bisect.bisect_right(offsets, start) - 1]
        end = offsets[bisect.bisect_left(offsets, end)]
        aligned.append(Span(start=start, end=end, type=span.type))
    return aligned


def project(rows, original, boundaries, row_spans, aggregate_spans, reserved=""):
    """把逐列遮罩投影到 JSON 碼位並與整體合併；逐列投影或結構不符即拋例外，整體命中先經 align()。"""
    spans = []
    for (_, text), offsets, items in zip(rows, boundaries, row_spans, strict=True):
        for span in items:
            if not 0 <= span.start < span.end <= len(text):
                raise ValueError()
            spans.append(Span(start=offsets[span.start], end=offsets[span.end], type=span.type))
    spans.extend(aligned for span in aggregate_spans for aligned in align(span, boundaries))
    merged = []
    boundary_sets = [set(offsets) for offsets in boundaries]
    for span in sorted(spans, key=lambda s: (s.start, -s.end)):
        if not any(span.start in offsets and span.end in offsets for offsets in boundary_sets):
            raise ValueError()
        if merged and span.start < merged[-1].end:
            old = merged[-1]
            merged[-1] = Span(start=old.start, end=max(old.end, span.end), type=old.type)
        else:
            merged.append(span)
    # reserved 為自訂指示原文；JSON 跳脫不影響全形占位符字樣，直接比對即可（D5）。
    masked, encoded_mapping = mask(original, merged, reserved=reserved)
    mapping = {key: json.loads('"' + value + '"') for key, value in encoded_mapping.items()}
    parsed = json.loads(masked)
    if len(parsed) != len(rows) or any(
        row["role"] != role or set(row) != {"role", "content"}
        for row, (role, _) in zip(parsed, rows, strict=True)
    ):
        raise ValueError()
    for span in spans:
        if not any(part.start <= span.start and part.end >= span.end for part in merged):
            raise ValueError()
    return merged, masked, mapping


async def prepare_context(
    conversation,
    message,
    client,
    action,
    *,
    rules: RuleSet = EMPTY_RULES,
    marks=(),
    override=None,
    target=None,
    reserved: str = "",
):
    """OverrideRejected 往上拋，由呼叫端記失敗；其餘例外一律判高危。"""
    mask_words, deny_words = propagated(conversation, message, marks)
    context_rules = rules.with_marks(mask_words, deny_words)
    rows, row_marks, keys, original, boundaries, usage = select_rows(conversation, message, marks)
    decisions = []
    current = []
    highlights = []

    def blocked(reason="CLASSIFIER_UNAVAILABLE", categories=None):
        result = ClassifyResponse(
            level="HIGH_RISK", categories=categories or [], spans=[], reason_code=reason, route=action
        )
        return Prepared(original, Decision(result, original, {}), usage, current, highlights)

    try:
        async with asyncio.timeout(120):
            for (_, text), items in zip(rows, row_marks, strict=True):
                decisions.append(await classify(text, client, action, rules=context_rules, marks=items))
            current = decisions[-1].result.spans
            highlights = list(decisions[-1].result.highlights)
            aggregate = await classify(
                original,
                client,
                action,
                rules=aggregate_rules(context_rules),
                marks=projected_allow(row_marks, boundaries),
            )
        all_decisions = [*decisions, aggregate]
        severity = {"SAFE": 0, "SENSITIVE": 1, "HIGH_RISK": 2}
        highest = max(all_decisions, key=lambda d: severity[d.result.level])
        categories = sorted({category for d in all_decisions for category in d.result.categories})
        # 任一歷史列帶 BLOCK 就提示，不看當則等級：當則也高危時，RAW 會連帶送出歷史紅色（D7）。
        history_block = any(h.kind == "BLOCK" for d in decisions[:-1] for h in d.result.highlights)
        if history_block or (
            highest.result.level == "HIGH_RISK" and decisions[-1].result.level != "HIGH_RISK"
        ):
            highlights.append(Highlight(start=0, end=len(message), kind="BLOCK", source="HISTORY"))
        if highest.result.level == "HIGH_RISK":
            prepared = blocked(highest.result.reason_code, categories)
            if override is None:
                return prepared
            first_pass = FirstPass(rows, row_marks, keys, boundaries, decisions, aggregate)
            return override_context(
                prepared, conversation, message, marks, override, target, context_rules, first_pass, reserved
            )
        merged, masked, mapping = project(
            rows,
            original,
            boundaries,
            [d.result.spans for d in decisions],
            aggregate.result.spans,
            reserved,
        )
        if highest.result.level == "SENSITIVE" and not merged:
            raise ValueError()
        level = "SENSITIVE" if merged else highest.result.level
        result = ClassifyResponse(
            level=level,
            categories=categories,
            spans=merged,
            reason_code="MASKED" if level == "SENSITIVE" else "CLEAN",
            route="CLOUD_MASKED" if level == "SENSITIVE" else "CLOUD",
        )
        return Prepared(original, Decision(result, masked, mapping), usage, current, highlights)
    except OverrideRejected:
        raise
    except Exception:
        return blocked()


@dataclass
class FirstPass:
    """首判選定的列與各列判定；覆寫重算只能在這些列上刪減，不得重新取視窗（D7）。"""

    rows: list
    row_marks: list
    keys: list
    boundaries: list
    decisions: list
    aggregate: Decision


def override_context(
    prepared, conversation, message, marks, override, target, context_rules, first_pass, reserved=""
):
    """核對合併後的判定，再排除未出境輪次並依 mode 確定性重算；重算失敗維持原高危決定。"""
    state = {}

    def recompute(mode):
        unsent = {t.request_id for t in completed_turns(conversation) if t.result.route in UNSENT}
        keep = [i for i, key in enumerate(first_pass.keys) if key[0] not in unsent]
        index = {key: i for i, key in enumerate(first_pass.keys)}
        if any(index[first_pass.keys[i]] != i for i in keep) or keep[-1] != len(first_pass.keys) - 1:
            raise ValueError()
        rows = [first_pass.rows[i] for i in keep]
        row_marks = [first_pass.row_marks[i] for i in keep]
        original, boundaries = serialize(rows)
        if len(original) > 12000:
            raise ValueError()
        whole = set()
        if mode == "MASK_ALL":
            # 整體 JSON 判定的 BLOCK 標示屬首判座標，映射回交疊的列整列遮罩；映射不到任何列即拋例外。
            for a, b in block_ranges(first_pass.aggregate.result.highlights):
                hit = {
                    i for i, offsets in enumerate(first_pass.boundaries) if a < offsets[-1] and offsets[0] < b
                }
                if not hit:
                    raise ValueError()
                whole |= hit
            # 整體判定不再套名單與標記字面值（aggregate_rules）；原本由整體紅色標示帶出的整列遮罩，
            # 改由逐列的名單／標記紅色標示帶出，MASK_ALL 不得比修正前少遮
            # （context-projection 決策 2，紅隊 M-1）。
            whole |= {
                i
                for i, decision in enumerate(first_pass.decisions)
                if any(h.kind == "BLOCK" and h.source in LITERAL_SOURCES for h in decision.result.highlights)
            }
        row_spans = []
        for i in keep:
            text = first_pass.rows[i][1]
            ranges = block_ranges(first_pass.decisions[i].result.highlights) if mode == "MASK_ALL" else []
            if i in whole and text:
                ranges.append((0, len(text)))
            exposure = prepare_exposure(text, context_rules, first_pass.row_marks[i])
            row_spans.append(exposure.override_spans(mode, ranges))
        aggregate = prepare_exposure(
            original, aggregate_rules(context_rules), projected_allow(row_marks, boundaries)
        )
        merged, masked, mapping = project(
            rows, original, boundaries, row_spans, aggregate.override_spans(mode), reserved
        )
        included = sum(1 for i in keep if first_pass.keys[i][1] == "user") - 1
        usage = ContextUsage(
            included_turns=included,
            omitted_turns=len(completed_turns(conversation)) - included,
            input_characters=len(original),
        )
        state.update(original=original, usage=usage, current=row_spans[-1])
        return masked, mapping, merged

    decision, overridden = apply_override(prepared.decision, message, marks, override, target, recompute)
    if not overridden:
        return prepared
    return Prepared(
        state["original"],
        decision,
        state["usage"],
        state["current"],
        prepared.current_highlights,
        overridden=True,
        original_reason=prepared.decision.result.reason_code,
    )
