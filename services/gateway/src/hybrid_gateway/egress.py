"""唯一雲端與金鑰明文咽喉點；判定故障不得走轉接器。"""

import json

from hybrid_gateway.models import CURATED_MODELS, ChatResponse, ProviderModel, Source, Target
from hybrid_gateway.ollama_client import OllamaClient
from hybrid_gateway.providers import (
    ProviderAnswer,
    call_provider,
    list_provider_models,
    probe_provider_capabilities,
)
from hybrid_gateway.risk import Decision
from hybrid_gateway.rules import restore
from hybrid_gateway.vault_secret import get_secret


class DispatchFailure(Exception):
    def __init__(self, code: str, status: int):
        self.code, self.status = code, status
        super().__init__(code)


async def provider_metadata(provider: str, *, vault=None) -> list[ProviderModel]:
    """純帳號 metadata 不收使用者內容，與對話共用解密咽喉。"""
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


async def probe_capabilities(provider: str, model: str, *, vault=None) -> dict:
    """僅供本機 CLI 探針；金鑰不得出現在回傳值或錯誤。"""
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


async def dispatch(decision: Decision, original: str, target: Target, client: OllamaClient, *, vault=None):
    result = decision.result.model_copy(deep=True)
    answer = None
    thinking = None
    sources = []
    if target.provider == "ollama" or result.level == "HIGH_RISK":
        if answers_locally(result, target):
            try:
                local = await client.answer(original, target.model if target.provider == "ollama" else None)
                answer, thinking = local.text, local.thinking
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
                web_search=True,
                reasoning_effort=target.reasoning_effort,
            )
            if not isinstance(reply, ProviderAnswer) or not isinstance(reply.text, str):
                raise TypeError()
            # 來源是第三方網址，不做占位符還原；還原只作用於答案。
            sources = [Source(**item) for item in reply.sources]
            answer = restore(reply.text, decision.mapping)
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
    )
