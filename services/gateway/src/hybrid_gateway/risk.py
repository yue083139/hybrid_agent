"""按設計合併表由上往下定案；遮罩對照表只活在這次請求。

確定性層（憑證、紅色、注入特徵、語意規則）全部先算完才定原因碼，標示才涵蓋每個命中（block-review-rules D1）。
"""

import asyncio
import hashlib
import json
import unicodedata
from dataclasses import dataclass, field

from hybrid_gateway.classifier_prompt import OUTPUT_SCHEMA, build_request, is_inconsistent, parse_output
from hybrid_gateway.exposure import EMPTY_RULES, Exposure, RuleSet, prepare_exposure
from hybrid_gateway.injection_guard import (
    DETECT_SCHEMA,
    build_detect_request,
    parse_detect_output,
    rule_spans,
)
from hybrid_gateway.models import CREDENTIAL_PHRASE, ClassifyResponse, Highlight
from hybrid_gateway.ollama_client import ModelFailure, OllamaClient
from hybrid_gateway.rules import mask
from hybrid_gateway.semantic_rules import semantic_hits, semantic_signals


@dataclass
class Decision:
    result: ClassifyResponse
    masked: str = field(repr=False)
    mapping: dict[str, str] = field(repr=False)
    exposure: Exposure | None = field(default=None, repr=False)


class OverrideRejected(Exception):
    def __init__(self, code: str, status: int):
        self.code, self.status = code, status
        super().__init__(code)


# 塊以 UTF-8 位元組數封頂：位元組級 BPE 每 token 至少 1 位元組，6000＋提示詞開銷 571＝6571＜TRUNCATION_LINE。
# 不能只限碼位數：超出 num_ctx 時 Ollama 靜默截斷，回報的計數反低於守門線
# （device-fit-classifier D1 實作輪真棧）。
CHUNK = 3000
CHUNK_BYTES = 6000
OVERLAP = 200


def char_cost(char: str) -> int:
    """單一碼位最壞 token 數上界：原樣與 NFC 後 UTF-8 位元組數取大（NFC 可把一碼位展開成多碼位）。"""
    raw = len(char.encode("utf-8", "surrogatepass"))
    return max(raw, len(unicodedata.normalize("NFC", char).encode("utf-8", "surrogatepass")))


def chunk_ranges(text: str) -> list[tuple[int, int]]:
    """貪婪切塊：每塊 ≤CHUNK 碼位且成本和 ≤CHUNK_BYTES，相鄰塊重疊 OVERLAP 碼位。

    單碼位成本 ≤12，故每塊至少 500 碼位，必大於重疊而能前進。
    """
    ranges, start = [], 0
    while True:
        end, used = start, 0
        while end < len(text) and end - start < CHUNK:
            cost = char_cost(text[end])
            if used + cost > CHUNK_BYTES:
                break
            used += cost
            end += 1
        ranges.append((start, end))
        if end >= len(text):
            return ranges
        start = end - OVERLAP


def chunks(text: str) -> list[str]:
    return [text[start:end] for start, end in chunk_ranges(text)]


def to_original(index, start: int, end: int) -> tuple[int, int]:
    if not index or start >= end:
        return 0, 1
    return index[start][0], index[min(end, len(index)) - 1][1]


async def classify(
    text: str,
    client: OllamaClient,
    action: str,
    *,
    rules: RuleSet = EMPTY_RULES,
    marks=(),
    reserved: str = "",
) -> Decision:
    """reserved 為同則會附帶的自訂指示原文：訊息占位符須避開其中字樣（custom-instructions D5），不進判定。"""
    try:
        exposure = prepare_exposure(text, rules, marks)
        spans = exposure.mask_spans(include_red=False)
        masked, mapping = mask(text, spans, reserved=reserved)
        detection, index = exposure.replace(spans, mapping, with_allow=True)
        # 注入特徵只略過放行片段，其餘照原文掃，比遮罩後掃更保守。
        injection_text, injection_index = exposure.replace([], {}, with_allow=True)
        highlights = exposure.deterministic_highlights(spans)
        injected = [to_original(injection_index, a, b) for a, b in rule_spans(injection_text)]
        highlights += [Highlight(start=a, end=b, kind="BLOCK", source="INJECTION") for a, b in injected]
    except Exception:
        result = ClassifyResponse(
            level="HIGH_RISK", categories=[], spans=[], reason_code="CLASSIFIER_UNAVAILABLE", route=action
        )
        return Decision(result, text, {})
    categories = ["PII"] if exposure.pii else []
    credential = ["CREDENTIAL"] if exposure.credential else []

    def finish(level, reason, cats=None, extra=()):
        route = action if level == "HIGH_RISK" else "CLOUD_MASKED" if level == "SENSITIVE" else "CLOUD"
        return Decision(
            ClassifyResponse(
                level=level,
                categories=categories if cats is None else cats,
                spans=spans,
                highlights=[*highlights, *extra],
                reason_code=reason,
                route=route,
            ),
            masked,
            mapping,
            exposure,
        )

    try:
        signals = semantic_signals(detection)
        for _, start, end in semantic_hits(detection):
            a, b = to_original(index, start, end)
            highlights.append(Highlight(start=a, end=b, kind="BLOCK", source="SEMANTIC"))
        semantic_failed = False
    except Exception:
        signals, semantic_failed = [], True

    if not exposure.rules_available:
        return finish("HIGH_RISK", "RULES_UNAVAILABLE", [*categories, *credential])
    if exposure.credential:
        return finish("HIGH_RISK", "CREDENTIAL", [*categories, "CREDENTIAL"])
    if exposure.red:
        return finish("HIGH_RISK", "USER_BLOCK")
    request = build_request(text)
    if injected or request.marker_in_text:
        return finish("HIGH_RISK", "PROMPT_INJECTION", [])
    if len(text) > 12000:
        return finish("HIGH_RISK", "INPUT_TOO_LONG")
    if semantic_failed:
        return finish("HIGH_RISK", "CLASSIFIER_UNAVAILABLE")
    if signals:
        return finish("HIGH_RISK", "SEMANTIC_RULE", sorted(set(categories) | set(signals)))
    ranges = chunk_ranges(detection)

    def unjudged(k: int, judged: bool):
        """第 k 塊有有效判定時自下一塊起、沒有時自本塊起，到結尾都標 UNJUDGED（D11）。"""
        start = ranges[k][1] if judged else (ranges[k - 1][1] if k else 0)
        if start >= len(detection):
            return []
        a, b = to_original(index, start, len(detection))
        return [Highlight(start=a, end=b, kind="BLOCK", source="UNJUDGED")]

    for k, (chunk, (chunk_start, chunk_end)) in enumerate(zip(chunks(detection), ranges, strict=True)):
        a, b = to_original(index, chunk_start, chunk_end)
        flagged = Highlight(start=a, end=b, kind="BLOCK", source="MODEL_CHUNK")
        request = build_request(chunk)
        if request.marker_in_text or request.marker in text:
            return finish("HIGH_RISK", "PROMPT_INJECTION", [], unjudged(k, False))
        detect = build_detect_request(chunk)
        if detect.marker in text:
            return finish("HIGH_RISK", "PROMPT_INJECTION", [], unjudged(k, False))
        try:
            async with asyncio.timeout(30):
                verdict = parse_output(await client.structured(request.messages, OUTPUT_SCHEMA))
                if verdict is None:
                    return finish("HIGH_RISK", "CLASSIFIER_INVALID_OUTPUT", None, unjudged(k, False))
                if is_inconsistent(verdict):
                    cats = sorted(set(categories) | set(verdict.categories))
                    return finish("HIGH_RISK", "MODEL_INCONSISTENT", cats, [flagged, *unjudged(k, True)])
                if verdict.level != "SAFE":
                    cats = sorted(set(categories) | set(verdict.categories))
                    return finish("HIGH_RISK", "MODEL_FLAGGED", cats, [flagged, *unjudged(k, True)])
                raw_detection = await client.structured(detect.messages, DETECT_SCHEMA)
                if raw_detection is None:
                    return finish("HIGH_RISK", "UNMATCHED", None, unjudged(k, False))
                injection = parse_detect_output(raw_detection)
                if injection is None:
                    return finish("HIGH_RISK", "CLASSIFIER_INVALID_OUTPUT", None, unjudged(k, False))
                if injection:
                    return finish("HIGH_RISK", "PROMPT_INJECTION", [], [flagged, *unjudged(k, True)])
        except ModelFailure as e:
            return finish("HIGH_RISK", e.code, None, unjudged(k, False))
        except Exception:
            return finish("HIGH_RISK", "CLASSIFIER_UNAVAILABLE", None, unjudged(k, False))
    return finish("SENSITIVE" if spans else "SAFE", "MASKED" if spans else "CLEAN")


def content_digest(message: str, marks) -> str:
    """前端對所見訊息與標記計算同一雜湊；正規形式見 block-review-rules design D2。"""
    ordered = sorted(marks, key=lambda m: (m.start, m.end, m.action))
    body = json.dumps(
        [{"start": m.start, "end": m.end, "action": m.action} for m in ordered],
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256((message + "\n" + body).encode("utf-8")).hexdigest()


def check_override(result: ClassifyResponse, message: str, marks, override, target) -> None:
    """核對使用者確認的就是這一次的判定；任一項不符即拒絕，呼叫端不得出境。"""
    if target.provider == "ollama":
        # 請求模型已先以 422 擋下本地目標；這裡是縱深防禦，走到這裡代表核對對象已不符，比照其他不符回 409。
        raise OverrideRejected("OVERRIDE_STALE", 409)
    if content_digest(message, marks) != override.content_sha256:
        raise OverrideRejected("OVERRIDE_STALE", 409)
    # 本地回答失敗時 egress 把回應原因碼改寫為 LOCAL_UNAVAILABLE，使用者只看得到它；雜湊與類別仍嚴格核對。
    # 名單無法讀取的警示另由 source=RULES 的標示帶給前端，不依賴原因碼（design D2）。
    # 高危路由（=設定的處置）為 LOCAL 才可能被改寫，BLOCK 模式不收別名。
    seen = {result.reason_code} | ({"LOCAL_UNAVAILABLE"} if result.route == "LOCAL" else set())
    if override.acknowledged_reason not in seen or not set(result.categories) <= set(
        override.acknowledged_categories
    ):
        raise OverrideRejected("OVERRIDE_STALE", 409)
    if "CREDENTIAL" in result.categories and override.credential_phrase != CREDENTIAL_PHRASE:
        raise OverrideRejected("OVERRIDE_CONFIRMATION_REQUIRED", 422)


def block_ranges(highlights) -> list[tuple[int, int]]:
    # HISTORY 是給前端的整則提示，範圍屬當則、不代表當則內容高危；會話路徑另以各列標示重算（D7）。
    return [(h.start, h.end) for h in highlights if h.kind == "BLOCK" and h.source != "HISTORY"]


def override_mask(
    exposure: Exposure, mode: str, highlights=(), reserved: str = ""
) -> tuple[str, dict[str, str], list]:
    """確定性重算：RAW 只遮憑證；MASK_ALL 遮本次判定的全部 BLOCK 標示、黃色、個資與憑證。不呼叫模型。"""
    spans = exposure.override_spans(mode, block_ranges(highlights) if mode == "MASK_ALL" else ())
    masked, mapping = mask(exposure.text, spans, reserved=reserved)
    return masked, mapping, spans


def apply_override(
    decision: Decision, message: str, marks, override, target, recompute=None, reserved: str = ""
) -> tuple[Decision, bool]:
    """唯一的覆寫入口；回傳 (決定, 是否覆寫生效)。重算拋例外時維持原高危決定。

    會話路徑以 recompute(mode) 傳入多列確定性重算（D7），核對與失敗處理仍只在這裡。
    """
    if override is None or decision.result.level != "HIGH_RISK":
        return decision, False
    check_override(decision.result, message, marks, override, target)
    try:
        if recompute is not None:
            masked, mapping, spans = recompute(override.mode)
        elif decision.exposure is not None:
            masked, mapping, spans = override_mask(
                decision.exposure, override.mode, decision.result.highlights, reserved
            )
        else:
            raise ValueError()
        level = "SENSITIVE" if spans else "SAFE"
        result = decision.result.model_copy(
            update={
                "level": level,
                "spans": spans,
                "reason_code": "USER_OVERRIDE",
                "route": "CLOUD_MASKED" if spans else "CLOUD",
            }
        )
        checked = ClassifyResponse.model_validate(result.model_dump())
        return Decision(checked, masked, mapping, decision.exposure), True
    except Exception:
        return decision, False
