"""以合成資料驗證 JSON 位移投影，尚未接入產品入口。"""

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/gateway/src"))
from hybrid_gateway.models import Span
from hybrid_gateway.risk import classify
from hybrid_gateway.rules import mask, restore


class SyntheticClient:
    async def structured(self, messages, schema):
        return json.dumps(
            {"injection": False, "evidence": ""}
            if "injection" in schema["properties"]
            else {"level": "SAFE", "categories": [], "reason": "synthetic"}
        )


def project(contents, decisions):
    parts = []
    projected = []
    ranges = []
    for content, decision in zip(contents, decisions, strict=True):
        prefix = ("[{" if not parts else ",{") + '"role":"user","content":'
        start = len("".join(parts)) + len(prefix) + 1
        offsets = [start]
        for character in content:
            offsets.append(
                offsets[-1] + len(json.dumps(character, ensure_ascii=False)) - 2
            )
        ranges.append(set(offsets))
        for span in decision.result.spans:
            projected.append(
                Span(start=offsets[span.start], end=offsets[span.end], type=span.type)
            )
        parts.append(prefix + json.dumps(content, ensure_ascii=False) + "}")
    return "".join(parts) + "]", projected, ranges


async def main():
    contents = [
        "\nA100000000",
        "統編" + chr(10) * 7 + "00000000",
        'literal 〔遮罩_1〕 and quote " slash \\ emoji 😀',
    ]
    decisions = [await classify(text, SyntheticClient(), "BLOCK") for text in contents]
    framed, spans, ranges = project(contents, decisions)
    aggregate = await classify(framed, SyntheticClient(), "BLOCK")
    spans += aggregate.result.spans
    ordered = []
    for span in sorted(spans, key=lambda s: (s.start, -s.end)):
        if not any(
            span.start in boundaries and span.end in boundaries for boundaries in ranges
        ):
            raise RuntimeError("UNSAFE_PROJECTION")
        if ordered and span.start < ordered[-1].end:
            previous = ordered[-1]
            ordered[-1] = Span(
                start=previous.start,
                end=max(previous.end, span.end),
                type=previous.type,
            )
        else:
            ordered.append(span)
    severity = {"SAFE": 0, "SENSITIVE": 1, "HIGH_RISK": 2}
    level = max(
        [d.result.level for d in decisions] + [aggregate.result.level],
        key=severity.__getitem__,
    )
    masked, encoded_mapping = mask(framed, ordered)
    mapping = {
        key: json.loads('"' + value + '"') for key, value in encoded_mapping.items()
    }
    restored = restore(" ".join(mapping), mapping)
    checks = {
        "projected_ids_masked": "A100000000" not in masked and "00000000" not in masked,
        "risk_not_downgraded": level == "SENSITIVE",
        "literal_placeholder_preserved": "〔遮罩_1〕" in masked
        and "〔遮罩_1〕" not in mapping,
        "json_framing_preserved": len(json.loads(masked)) == len(contents),
        "decoded_restoration": "A100000000" in restored and "00000000" in restored,
        "original_roundtrip": [row["content"] for row in json.loads(framed)]
        == contents,
    }
    result = {
        "synthetic_only": True,
        "prototype_only": True,
        "checks": checks,
        "passed": all(checks.values()),
    }
    output = Path("probes/results/2026-10-10-conversation-context.json")
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
