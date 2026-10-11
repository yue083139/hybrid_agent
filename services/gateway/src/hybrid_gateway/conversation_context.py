"""保留逐則敏感片段，再投影至 JSON 合併；任一異常均禁止出境。"""

import asyncio
import json
from dataclasses import dataclass, field

from hybrid_gateway.conversation_models import ContextUsage
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.models import ClassifyResponse, Span
from hybrid_gateway.risk import Decision, classify
from hybrid_gateway.rules import mask


@dataclass
class Prepared:
    original: str = field(repr=False)
    decision: Decision = field(repr=False)
    usage: ContextUsage
    current_spans: list[Span]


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


def select_context(conversation, message):
    completed = [t for t in conversation.turns if t.status == "completed" and t.result is not None]
    rows = [("user", message)]
    included = 0
    original, _ = serialize(rows)
    if len(original) > 12000:
        raise HistoryError("CONTEXT_LIMIT")
    for turn in reversed(completed[-8:]):
        candidate = [("user", turn.message), ("assistant", turn.result.answer or ""), *rows]
        framed, _ = serialize(candidate)
        if len(framed) > 12000:
            break
        rows = candidate
        included += 1
    original, boundaries = serialize(rows)
    return (
        rows,
        original,
        boundaries,
        ContextUsage(
            included_turns=included, omitted_turns=len(completed) - included, input_characters=len(original)
        ),
    )


async def prepare_context(conversation, message, client, action):
    rows, original, boundaries, usage = select_context(conversation, message)
    decisions = []
    current = []

    def blocked(reason="CLASSIFIER_UNAVAILABLE", categories=None):
        result = ClassifyResponse(
            level="HIGH_RISK", categories=categories or [], spans=[], reason_code=reason, route=action
        )
        return Prepared(original, Decision(result, original, {}), usage, current)

    try:
        async with asyncio.timeout(120):
            for _, text in rows:
                decisions.append(await classify(text, client, action))
            current = decisions[-1].result.spans
            aggregate = await classify(original, client, action)
        all_decisions = [*decisions, aggregate]
        severity = {"SAFE": 0, "SENSITIVE": 1, "HIGH_RISK": 2}
        highest = max(all_decisions, key=lambda d: severity[d.result.level])
        categories = sorted({category for d in all_decisions for category in d.result.categories})
        if highest.result.level == "HIGH_RISK":
            return blocked(highest.result.reason_code, categories)
        spans = []
        for (_, text), offsets, decision in zip(rows, boundaries, decisions, strict=True):
            for span in decision.result.spans:
                if not 0 <= span.start < span.end <= len(text):
                    raise ValueError()
                spans.append(Span(start=offsets[span.start], end=offsets[span.end], type=span.type))
        spans.extend(aggregate.result.spans)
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
        if highest.result.level == "SENSITIVE" and not merged:
            raise ValueError()
        masked, encoded_mapping = mask(original, merged)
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
        level = "SENSITIVE" if merged else highest.result.level
        result = ClassifyResponse(
            level=level,
            categories=categories,
            spans=merged,
            reason_code="MASKED" if level == "SENSITIVE" else "CLEAN",
            route="CLOUD_MASKED" if level == "SENSITIVE" else "CLOUD",
        )
        return Prepared(original, Decision(result, masked, mapping), usage, current)
    except Exception:
        return blocked()
