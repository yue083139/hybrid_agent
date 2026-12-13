"""唯一雲端與金鑰明文咽喉點；判定故障不得走轉接器。"""

import json
from dataclasses import dataclass
from typing import Literal

from pydantic import SecretStr

from hybrid_gateway.instructions import NOT_SET, WITHHELD, Attachment, instructions_status
from hybrid_gateway.models import (
    CURATED_MODELS,
    ChatResponse,
    ClassifyResponse,
    ProviderModel,
    Source,
    Target,
)
from hybrid_gateway.ollama_client import OllamaClient
from hybrid_gateway.provider_controls import Snapshot
from hybrid_gateway.providers import (
    ProviderAnswer,
    call_provider,
    list_provider_models,
    probe_provider_capabilities,
    stream_provider,
)
from hybrid_gateway.risk import Decision
from hybrid_gateway.rules import restore
from hybrid_gateway.streaming import ReleaseBuffer, StreamFailure, until_stopped
from hybrid_gateway.vault_secret import get_secret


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


@dataclass
class Route:
    """路由前半：dispatch 與串流兩段共用，防止口徑漂移（streaming-replies D4）。金鑰不在此取。"""

    result: ClassifyResponse
    kind: Literal["local", "cloud", "none"]
    message: str | None
    system: str | None
    mapping: dict[str, str]
    instructions: Attachment


def _route(decision: Decision, original: str, target: Target, instructions: Attachment) -> Route:
    result = decision.result.model_copy(deep=True)
    if instructions.text is not None and set(instructions.mapping) & set(decision.mapping):
        # 兩段占位符撞號即無法正確還原：不附帶，訊息照常（D5）。
        instructions = WITHHELD
    mapping = {**decision.mapping, **instructions.mapping}
    kind, message = "none", None
    if target.provider == "ollama" or result.level == "HIGH_RISK":
        if answers_locally(result, target):
            # 本地回答一律用原文（不出境，無需遮罩）
            kind, message = "local", original
    elif result.level in {"SAFE", "SENSITIVE"}:
        kind = "cloud"
        message = decision.masked if result.level == "SENSITIVE" else original
    else:
        result.route = "BLOCK"
        result.reason_code = "UNMATCHED"
    return Route(result, kind, message, instructions.text, mapping, instructions)


def _response(route: Route, target: Target, result, answer, *, sources=(), thinking=None, stopped=None):
    return ChatResponse(
        **result.model_dump(),
        answer=answer,
        requested_provider=target.provider,
        sources=list(sources),
        thinking=thinking,
        instructions_status=instructions_status(route.instructions, result.route),
        stopped=stopped,
    )


def _local_model(target: Target) -> str | None:
    return target.model if target.provider == "ollama" else None


def _system(route: Route) -> dict:
    # 不附帶時連參數都不帶，與未有此功能時的呼叫完全相同（custom-instructions D6）。
    return {"system": route.system} if route.system is not None else {}


async def dispatch(
    decision: Decision,
    original: str,
    target: Target,
    client: OllamaClient,
    *,
    vault=None,
    controls,
    instructions: Attachment = NOT_SET,
):
    """instructions 為呼叫端判定過的指示附帶形式；雲端與本機同口徑使用（custom-instructions D2、D7）。"""
    snapshot = require_enabled(controls, target.provider)
    route = _route(decision, original, target, instructions)
    result = route.result
    answer = None
    thinking = None
    sources = []
    if route.kind == "local":
        try:
            local = await client.answer(route.message, _local_model(target), **_system(route))
            answer, thinking = restore(local.text, route.instructions.mapping), local.thinking
            result.route = "LOCAL"
        except Exception:
            result.route = "BLOCK"
            result.reason_code = "LOCAL_UNAVAILABLE"
    elif route.kind == "cloud":
        try:
            secret = get_secret(target.provider, vault=vault)
        except Exception:
            raise DispatchFailure("VAULT_UNAVAILABLE", 503) from None
        if secret is None:
            raise DispatchFailure("KEY_NOT_CONFIGURED", 409)
        try:
            reply = await call_provider(
                target.provider,
                target.model,
                route.message,
                secret,
                web_search=snapshot.web_search,
                reasoning_effort=target.reasoning_effort,
                **_system(route),
            )
            if not isinstance(reply, ProviderAnswer) or not isinstance(reply.text, str):
                raise TypeError()
            # 來源是第三方網址，不做占位符還原；還原只作用於答案。
            sources = [Source(**item) for item in reply.sources]
            answer = restore(reply.text, route.mapping)
            result.route = "CLOUD_MASKED" if result.level == "SENSITIVE" else "CLOUD"
        except Exception:
            raise DispatchFailure("PROVIDER_ERROR", 502) from None
    return _response(route, target, result, answer, sources=sources, thinking=thinking)


@dataclass
class StreamPlan:
    """只存在該請求記憶體；不入日誌、不持久化（streaming-replies D4）。"""

    route: Route
    secret: SecretStr | None
    web_search: bool


async def prepare_stream(
    decision: Decision,
    original: str,
    target: Target,
    *,
    vault=None,
    controls,
    instructions: Attachment = NOT_SET,
) -> StreamPlan:
    """200 之前跑完的前置檢查：啟停、控制可讀、金鑰；錯誤由呼叫端轉 JSON。"""
    snapshot = require_enabled(controls, target.provider)
    route = _route(decision, original, target, instructions)
    secret = None
    if route.kind == "cloud":
        try:
            secret = get_secret(target.provider, vault=vault)
        except Exception:
            raise DispatchFailure("VAULT_UNAVAILABLE", 503) from None
        if secret is None:
            raise DispatchFailure("KEY_NOT_CONFIGURED", 409)
    return StreamPlan(route, secret, snapshot.web_search)


async def run_stream(
    plan: StreamPlan, target: Target, client: OllamaClient, *, controls, sink, stop
) -> ChatResponse:
    """200 之後的生成。第二份快照只判啟停；搜尋值取 plan 裡第一份快照的值（D4）。

    停止 ⇒ 回 stopped 結果（只含已釋出部分）；失敗 ⇒ StreamFailure（錯誤碼進 error 事件）。
    """
    snapshot = require_enabled(controls, target.provider)
    del snapshot
    route = plan.route
    result = route.result.model_copy(deep=True)
    if route.kind == "none":
        return _response(route, target, result, None)
    cloud = route.kind == "cloud"
    buffer = ReleaseBuffer(
        route.mapping if cloud else route.instructions.mapping,
        plan.secret.get_secret_value() if cloud else None,
    )
    emitted = False

    async def on_text(chunk: str):
        nonlocal emitted
        if stop.is_set():
            return
        text = buffer.feed(chunk)
        if text:
            emitted = True
            await sink(text)

    if cloud:
        upstream = stream_provider(
            target.provider,
            target.model,
            route.message,
            plan.secret,
            web_search=plan.web_search,
            reasoning_effort=target.reasoning_effort,
            on_text=on_text,
            **_system(route),
        )
        result.route = "CLOUD_MASKED" if result.level == "SENSITIVE" else "CLOUD"
    else:
        upstream = client.answer_stream(
            route.message, _local_model(target), on_text=on_text, **_system(route)
        )
    try:
        finished, reply = await until_stopped(upstream, stop)
        if not finished:
            # 停止：只保存已釋出部分，扣住的尾段丟棄（D6）。
            if not cloud:
                result.route = "LOCAL"
            return _response(route, target, result, buffer.released_text, stopped=True)
        if cloud:
            if not isinstance(reply, ProviderAnswer) or not isinstance(reply.text, str):
                raise TypeError()
            sources = [Source(**item) for item in reply.sources]
            thinking = None
        else:
            sources, thinking = [], reply.thinking
        tail = buffer.finish(reply.text)
        if tail:
            emitted = True
            await sink(tail)
    except Exception:
        if cloud:
            raise StreamFailure("PROVIDER_ERROR") from None
        if emitted:
            # 已送出逐段後失敗：不當停止保存半截（D4 本地中途失敗）。
            raise StreamFailure("LOCAL_UNAVAILABLE") from None
        result.route = "BLOCK"
        result.reason_code = "LOCAL_UNAVAILABLE"
        return _response(route, target, result, None)
    if not cloud:
        result.route = "LOCAL"
    return _response(route, target, result, buffer.released_text, sources=sources, thinking=thinking)
