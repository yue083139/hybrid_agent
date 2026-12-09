"""自訂指示的判定快取與附帶決定（custom-instructions D1～D3、D5）。

指示是會出境的使用者內容：只有判定明確為 SAFE／SENSITIVE 才可附帶，任何一環失敗一律不附帶。
快取只存判定摘要、不存文字；判定失敗類結果不入快取，下一則照樣重判（評審 M2）。
"""

import asyncio
import hashlib
from dataclasses import dataclass, field

from hybrid_gateway.exposure import RuleSet, prepare_exposure
from hybrid_gateway.models import ClassifyResponse
from hybrid_gateway.risk import classify
from hybrid_gateway.rules import mask

# 判定失敗類原因碼；ModelFailure 帶出的碼（ollama_client）都在其中。逾時另以例外分支處理。
FAILURE_REASONS = frozenset(
    {
        "CLASSIFIER_UNAVAILABLE",
        "CLASSIFIER_INVALID_OUTPUT",
        "CLASSIFIER_TRUNCATED",
        "UNMATCHED",
        "RULES_UNAVAILABLE",
    }
)
JUDGE_TIMEOUT = 60


def failed_verdict() -> ClassifyResponse:
    return ClassifyResponse(
        level="HIGH_RISK", categories=[], spans=[], reason_code="CLASSIFIER_UNAVAILABLE", route="BLOCK"
    )


def cache_key(text: str, rules: RuleSet):
    # RuleSet 為 frozen dataclass，名單值相等即同鍵；分類模型與判定程式在行程內固定，重啟即清空。
    return hashlib.sha256(text.encode("utf-8")).hexdigest(), rules


class VerdictCache:
    """只放一段指示的判定摘要；寫入、刪除或停用時清空。"""

    def __init__(self):
        self._key = None
        self._result: ClassifyResponse | None = None

    def get(self, key) -> ClassifyResponse | None:
        if self._key is not None and self._key == key and self._result is not None:
            return self._result.model_copy(deep=True)
        return None

    def put(self, key, result: ClassifyResponse) -> None:
        if result.reason_code in FAILURE_REASONS:
            return
        self._key, self._result = key, result.model_copy(deep=True)

    def clear(self) -> None:
        self._key, self._result = None, None


async def judge(text: str, client, rules: RuleSet, cache: VerdictCache) -> ClassifyResponse:
    """指示自己的獨立判定（D8）：只含指示文字，不含任何訊息。"""
    key = cache_key(text, rules)
    hit = cache.get(key)
    if hit is not None:
        return hit
    try:
        async with asyncio.timeout(JUDGE_TIMEOUT):
            result = (await classify(text, client, "BLOCK", rules=rules)).result
    except Exception:
        return failed_verdict()
    cache.put(key, result)
    return result


@dataclass(frozen=True)
class Attachment:
    """可附帶的指示文字與還原表；不帶狀態，狀態由 dispatch 在最終路由定下後算出（評審 m3）。

    requested＝使用者有啟用的指示（或讀取失敗而無法確定）；text 為 None 即不附帶。
    """

    requested: bool = False
    text: str | None = field(default=None, repr=False)
    mapping: dict = field(default_factory=dict, repr=False)
    masked: bool = False


NOT_SET = Attachment()
WITHHELD = Attachment(requested=True)


def read_instructions(state):
    """回傳 (紀錄或 None, 是否讀取失敗)。庫不存在即未設定；庫存在卻讀不到即失敗。"""
    vault = state.vault
    if vault is None:
        path = state.settings.vault_path
        return None, path is not None and path.exists()
    try:
        return vault.get_instructions(), False
    except Exception:
        return None, True


async def attachment_for(state, client, rules, loaded, decision, original, *, will_answer, marks):
    """訊息會被回答（雲端或本機）時才判定指示；否則不附帶也不判定。marks＝(遮罩字面值, 不出境字面值)。"""
    if not will_answer:
        return NOT_SET
    return await resolve_instructions(
        state,
        client,
        rules,
        loaded,
        mark_mask=marks[0],
        mark_deny=marks[1],
        reserved=original + decision.masked,
        message_keys=tuple(decision.mapping),
    )


def reserved_text(loaded) -> str:
    """供訊息遮罩避開指示原文中的占位符字樣（D5 雙向避開）；未啟用或讀不到時回空字串。"""
    record, _ = loaded
    return record.text if record is not None and record.enabled else ""


def instructions_status(attachment: Attachment, route: str) -> str:
    """狀態只在最終路由定下後算（評審 m3）：BLOCK 一律 NONE，未啟用 NONE，未附帶 WITHHELD。"""
    if route == "BLOCK" or not attachment.requested:
        return "NONE"
    if attachment.text is None:
        return "WITHHELD"
    return "APPLIED_MASKED" if attachment.masked else "APPLIED"


async def resolve_instructions(
    state,
    client,
    rules: RuleSet,
    loaded,
    *,
    mark_mask=(),
    mark_deny=(),
    reserved: str = "",
    message_keys=(),
) -> Attachment:
    """決定這一則可附帶的指示形式；預設不附帶，只有明確 SAFE／SENSITIVE 才填 text（D2、D3）。

    mark_mask／mark_deny 為當下的標記字面值，每則確定性比對、不進快取鍵（評審 B1）。
    reserved 為訊息原文與遮罩後文字，message_keys 為訊息還原表鍵，指示占位符須避開（D5）。
    """
    record, failed = loaded
    if failed:
        return WITHHELD
    if record is None or not record.enabled:
        return NOT_SET
    try:
        verdict = await judge(record.text, client, rules, state.instructions_cache)
        if verdict.level not in {"SAFE", "SENSITIVE"}:
            return WITHHELD
        exposure = prepare_exposure(record.text, rules.with_marks(mark_mask, mark_deny))
        if not exposure.rules_available or exposure.credential or exposure.red:
            return WITHHELD
        spans = exposure.mask_spans(include_red=False)
        if verdict.level == "SENSITIVE" and not spans:
            return WITHHELD
        if not spans:
            return Attachment(requested=True, text=record.text)
        masked, mapping = mask(record.text, spans, reserved=reserved + "".join(message_keys))
        if set(mapping) & set(message_keys):
            return WITHHELD
        return Attachment(requested=True, text=masked, mapping=mapping, masked=True)
    except Exception:
        return WITHHELD
