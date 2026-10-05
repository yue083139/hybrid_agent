"""按設計合併表由上往下定案；遮罩對照表只活在這次請求。"""

import asyncio
from dataclasses import dataclass, field

from hybrid_gateway.classifier_prompt import OUTPUT_SCHEMA, build_request, is_inconsistent, parse_output
from hybrid_gateway.injection_guard import DETECT_SCHEMA, build_detect_request, parse_detect_output, rule_hits
from hybrid_gateway.models import ClassifyResponse
from hybrid_gateway.ollama_client import ModelFailure, OllamaClient
from hybrid_gateway.rules import mask, recognize
from hybrid_gateway.semantic_rules import semantic_signals


@dataclass
class Decision:
    result: ClassifyResponse
    masked: str = field(repr=False)
    mapping: dict[str, str] = field(repr=False)


def chunks(text: str) -> list[str]:
    return [text[start : start + 3000] for start in range(0, max(1, len(text) - 200), 2800)]


async def classify(text: str, client: OllamaClient, action: str) -> Decision:
    spans = recognize(text)
    masked, mapping = mask(text, spans)
    categories = ["PII"] if any(s.type not in {"API_KEY", "PASSWORD"} for s in spans) else []

    def finish(level, reason, cats=None):
        route = action if level == "HIGH_RISK" else "CLOUD_MASKED" if level == "SENSITIVE" else "CLOUD"
        return Decision(
            ClassifyResponse(
                level=level,
                categories=categories if cats is None else cats,
                spans=spans,
                reason_code=reason,
                route=route,
            ),
            masked,
            mapping,
        )

    if any(s.type in {"API_KEY", "PASSWORD"} for s in spans):
        return finish("HIGH_RISK", "CREDENTIAL", [*categories, "CREDENTIAL"])
    request = build_request(text)
    if rule_hits(text) or request.marker_in_text:
        return finish("HIGH_RISK", "PROMPT_INJECTION", [])
    if len(text) > 12000:
        return finish("HIGH_RISK", "INPUT_TOO_LONG")
    try:
        signals = semantic_signals(masked)
    except Exception:
        return finish("HIGH_RISK", "CLASSIFIER_UNAVAILABLE")
    if signals:
        return finish("HIGH_RISK", "SEMANTIC_RULE", sorted(set(categories) | set(signals)))
    for chunk in chunks(masked):
        request = build_request(chunk)
        if request.marker_in_text or request.marker in text:
            return finish("HIGH_RISK", "PROMPT_INJECTION", [])
        detect = build_detect_request(chunk)
        if detect.marker in text:
            return finish("HIGH_RISK", "PROMPT_INJECTION", [])
        try:
            async with asyncio.timeout(30):
                verdict = parse_output(await client.structured(request.messages, OUTPUT_SCHEMA))
                if verdict is None:
                    return finish("HIGH_RISK", "CLASSIFIER_INVALID_OUTPUT")
                if is_inconsistent(verdict):
                    return finish(
                        "HIGH_RISK", "MODEL_INCONSISTENT", sorted(set(categories) | set(verdict.categories))
                    )
                if verdict.level != "SAFE":
                    return finish(
                        "HIGH_RISK", "MODEL_FLAGGED", sorted(set(categories) | set(verdict.categories))
                    )
                raw_detection = await client.structured(detect.messages, DETECT_SCHEMA)
                if raw_detection is None:
                    return finish("HIGH_RISK", "UNMATCHED")
                injection = parse_detect_output(raw_detection)
                if injection is None:
                    return finish("HIGH_RISK", "CLASSIFIER_INVALID_OUTPUT")
                if injection:
                    return finish("HIGH_RISK", "PROMPT_INJECTION", [])
        except ModelFailure as e:
            return finish("HIGH_RISK", e.code)
        except Exception:
            return finish("HIGH_RISK", "CLASSIFIER_UNAVAILABLE")
    return finish("SENSITIVE" if spans else "SAFE", "MASKED" if spans else "CLEAN")
