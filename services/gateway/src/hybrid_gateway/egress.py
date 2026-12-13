"""唯一雲端與金鑰明文咽喉點；判定故障不得走轉接器。"""

import json
from typing import Literal

from hybrid_gateway.instructions import NOT_SET, WITHHELD, Attachment, instructions_status
from hybrid_gateway.models import CURATED_MODELS, ChatResponse, ProviderModel, Source, Target
from hybrid_gateway.ollama_client import OllamaClient
from hybrid_gateway.provider_controls import Snapshot
from hybrid_gateway.providers import (
    ProviderAnswer,
    call_provider,
    list_provider_models,
    probe_provider_capabilities,
)
from hybrid_gateway.risk import Decision
from hybrid_gateway.rules import restore
from hybrid_gateway.vault_secret import get_secret

# 固定句只在此組裝進 system；不進判定、注入偵測與分類請求（answer-language D3、D5）。
LANGUAGE_LINES = {
    "NONE": None,
    "ZH_HANT": "所有問題請以繁體中文回答，除了專業術語、名詞可使用原文。",
    "ZH_HANS": (
        "所有问题请一律以简体中文回答，即使提问使用繁体中文也要改用简体中文；"  # zh-hant: allow
        "专业术语、名词可使用原文。"  # zh-hant: allow
    ),
    "EN": "Answer all questions in English. Technical terms and proper nouns may keep their original form.",
}


class DispatchFailure(Exception):
    def __init__(self, code: str, status: int):
        self.code, self.status = code, status
        super().__init__(code)


def require_enabled(controls, provider: str) -> Snapshot:
    """取一次控制快照並檢查啟停；同一請求的搜尋值只能用這份回傳快照（provider-controls D1、D5）。"""
    snapshot = controls.snapshot()
    if provider == "ollama":
        return snapshot
    if not snapshot.available:
        raise DispatchFailure("PROVIDER_CONTROLS_UNAVAILABLE", 503)
    if not snapshot.enabled(provider):
        raise DispatchFailure("PROVIDER_DISABLED", 409)
    return snapshot


async def provider_metadata(provider: str, *, vault=None, controls) -> list[ProviderModel]:
    """純帳號 metadata 不收使用者內容，與對話共用解密咽喉。"""
    snapshot = require_enabled(controls, provider)
    del snapshot
    try:
        secret = get_secret(provider, vault=vault)
    except Exception:
        raise DispatchFailure("VAULT_UNAVAILABLE", 503) from None
    if secret is None:
        raise DispatchFailure("KEY_NOT_CONFIGURED", 409)
    try:
        ids = await list_provider_models(provider, secret)
        return [
            ProviderModel(
                id=model_id,
                tier="primary" if model_id in CURATED_MODELS[provider] else "other",
                supported_reasoning_efforts=(
                    [CURATED_MODELS[provider][model_id]] if model_id in CURATED_MODELS[provider] else []
                ),
                default_reasoning_effort=CURATED_MODELS[provider].get(model_id),
            )
            for model_id in ids
        ]
    except Exception:
        raise DispatchFailure("PROVIDER_ERROR", 502) from None


async def probe_capabilities(provider: str, model: str, *, vault=None, controls) -> dict:
    """僅供本機 CLI 探針；金鑰不得出現在回傳值或錯誤。"""
    snapshot = require_enabled(controls, provider)
    # 探針本身就是搜尋請求；搜尋關時不得送出（CLI 專用碼，不進契約）。
    if not snapshot.web_search:
        raise DispatchFailure("WEB_SEARCH_DISABLED", 409)
    try:
        secret = get_secret(provider, vault=vault)
    except Exception:
        raise DispatchFailure("VAULT_UNAVAILABLE", 503) from None
    if secret is None:
        raise DispatchFailure("KEY_NOT_CONFIGURED", 409)
    try:
        result = await probe_provider_capabilities(provider, model, secret)
        encoded = json.dumps(result, ensure_ascii=False)
        if secret.get_secret_value() in encoded:
            raise ValueError()
        return result
    except Exception:
        raise DispatchFailure("PROVIDER_ERROR", 502) from None


def answers_locally(result, target: Target) -> bool:
    """唯一的本地回答條件：使用者選本地模型一律本地回答；雲端目標只在高危且設定為本地回答時降級。"""
    if target.provider == "ollama":
        return True
    return result.level == "HIGH_RISK" and result.route != "BLOCK"


async def dispatch(
    decision: Decision,
    original: str,
    target: Target,
    client: OllamaClient,
    *,
    vault=None,
    controls,
    instructions: Attachment = NOT_SET,
    language: Literal["NONE", "ZH_HANT", "ZH_HANS", "EN"] = "NONE",
):
    """instructions 為呼叫端判定過的指示附帶形式；雲端與本機同口徑使用（custom-instructions D2、D7）。"""
    snapshot = require_enabled(controls, target.provider)
    if language not in LANGUAGE_LINES:
        raise ValueError()
    result = decision.result.model_copy(deep=True)
    if instructions.text is not None and set(instructions.mapping) & set(decision.mapping):
        # 兩段占位符撞號即無法正確還原：不附帶，訊息照常（D5）。
        instructions = WITHHELD
    line = LANGUAGE_LINES[language]
    # 語言句在前、指示在後；兩者皆無則不帶 system，與未有此功能時的呼叫完全相同。
    system = "\n\n".join(part for part in (line, instructions.text) if part) or None
    mapping = {**decision.mapping, **instructions.mapping}
    answer = None
    thinking = None
    sources = []
    if target.provider == "ollama" or result.level == "HIGH_RISK":
        if answers_locally(result, target):
            try:
                local = await client.answer(
                    original,
                    target.model if target.provider == "ollama" else None,
                    **({"system": system} if system is not None else {}),
                )
                answer, thinking = restore(local.text, instructions.mapping), local.thinking
                result.route = "LOCAL"
            except Exception:
                result.route = "BLOCK"
                result.reason_code = "LOCAL_UNAVAILABLE"
    elif result.level in {"SAFE", "SENSITIVE"}:
        try:
            secret = get_secret(target.provider, vault=vault)
        except Exception:
            raise DispatchFailure("VAULT_UNAVAILABLE", 503) from None
        if secret is None:
            raise DispatchFailure("KEY_NOT_CONFIGURED", 409)
        message = decision.masked if result.level == "SENSITIVE" else original
        try:
            reply = await call_provider(
                target.provider,
                target.model,
                message,
                secret,
                web_search=snapshot.web_search,
                reasoning_effort=target.reasoning_effort,
                # 不附帶時連參數都不帶，與未有此功能時的呼叫完全相同（D6）。
                **({"system": system} if system is not None else {}),
            )
            if not isinstance(reply, ProviderAnswer) or not isinstance(reply.text, str):
                raise TypeError()
            # 來源是第三方網址，不做占位符還原；還原只作用於答案。
            sources = [Source(**item) for item in reply.sources]
            answer = restore(reply.text, mapping)
            result.route = "CLOUD_MASKED" if result.level == "SENSITIVE" else "CLOUD"
        except Exception:
            raise DispatchFailure("PROVIDER_ERROR", 502) from None
    else:
        result.route = "BLOCK"
        result.reason_code = "UNMATCHED"
    return ChatResponse(
        **result.model_dump(),
        answer=answer,
        requested_provider=target.provider,
        sources=sources,
        thinking=thinking,
        instructions_status=instructions_status(instructions, result.route),
    )
