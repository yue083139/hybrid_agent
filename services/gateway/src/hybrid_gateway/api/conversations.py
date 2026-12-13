"""同源會話入口；客戶端不能提供歷史或內部 reservation。"""

import asyncio
import logging
import secrets
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from hybrid_gateway.api.rules import load_rules
from hybrid_gateway.api_guard import origin_allowed
from hybrid_gateway.conversation_context import prepare_context, propagated
from hybrid_gateway.conversation_models import (
    Conversation,
    ConversationChat,
    ConversationChatResponse,
    ConversationCreate,
    ConversationList,
    ConversationSummary,
    ConversationUpdate,
    TurnMarksUpdate,
    UUIDText,
)
from hybrid_gateway.egress import DispatchFailure, answers_locally, dispatch
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.history_key import acquire_history_key
from hybrid_gateway.instructions import attachment_for, instructions_status, read_instructions, reserved_text
from hybrid_gateway.provider_controls import audit_refusal
from hybrid_gateway.risk import OverrideRejected

router = APIRouter(prefix="/v1/conversations")


class HistoryGuard:
    def __init__(self, app, settings):
        self.app = app
        self.settings = settings

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/v1/conversations"):
            await self.app(scope, receive, send)
            return

        async def no_store(message):
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"cache-control"]
                message = {**message, "headers": [*headers, (b"cache-control", b"no-store")]}
            await send(message)

        if not origin_allowed(scope, self.settings):
            await JSONResponse({"code": "ORIGIN_REJECTED"}, status_code=403)(scope, receive, no_store)
            return
        if scope["method"] in {"POST", "PATCH", "PUT"}:
            media = [
                v.split(b";", 1)[0].strip().lower()
                for k, v in scope["headers"]
                if k.lower() == b"content-type"
            ]
            if media != [b"application/json"]:
                await JSONResponse({"code": "UNSUPPORTED_MEDIA_TYPE"}, status_code=415)(
                    scope, receive, no_store
                )
                return
        await self.app(scope, receive, no_store)


def store_for_app(app):
    if not app.state.storage_available:
        raise HistoryError("HISTORY_KEY_UNAVAILABLE")
    if app.state.history_backup_error:
        raise HistoryError()
    if app.state.history is not None:
        return app.state.history
    key = acquire_history_key(app.state.settings.history_master_key)
    return ConversationStore(app.state.history_backend, key)


def store_for(request):
    return store_for_app(request.app)


@router.post("", response_model=Conversation, status_code=201)
async def create(body: ConversationCreate, request: Request):
    return await store_for(request).create(body.target)


@router.get("", response_model=ConversationList)
async def listing(request: Request):
    rows = await store_for(request).list()
    return ConversationList(
        conversations=[ConversationSummary.model_validate(c.model_dump(exclude={"turns"})) for c in rows]
    )


@router.get("/{conversation_id}", response_model=Conversation)
async def read(conversation_id: UUIDText, request: Request):
    return await store_for(request).get(conversation_id)


@router.patch("/{conversation_id}", response_model=Conversation)
async def update(conversation_id: UUIDText, body: ConversationUpdate, request: Request):
    return await store_for(request).update(
        conversation_id, body.expected_revision, title=body.title, target=body.target
    )


@router.patch("/{conversation_id}/turns/{request_id}/marks", response_model=Conversation)
async def update_marks(
    conversation_id: UUIDText, request_id: UUIDText, body: TurnMarksUpdate, request: Request
):
    try:
        return await store_for(request).update_marks(
            conversation_id, request_id, body.expected_revision, body.marks
        )
    except ValueError:
        raise RequestValidationError([{"loc": ("body", "marks"), "type": "value_error", "msg": ""}]) from None


@router.delete("/{conversation_id}", status_code=204)
async def delete(conversation_id: UUIDText, request: Request, expected_revision: Annotated[int, Query(ge=0)]):
    await store_for(request).delete(conversation_id, expected_revision)
    return Response(status_code=204)


@router.post("/{conversation_id}/chat", response_model=ConversationChatResponse)
async def chat(conversation_id: UUIDText, body: ConversationChat, request: Request):
    store = store_for(request)
    work = await store.reserve(conversation_id, body)
    if work.token is None:
        return ConversationChatResponse(
            conversation_id=work.conversation.id, revision=work.conversation.revision, turn=work.turn
        )
    started = False
    try:
        async with asyncio.timeout(240) as deadline:
            state = request.app.state
            rules = load_rules(state)
            loaded = read_instructions(state)
            try:
                prepared = await prepare_context(
                    work.conversation,
                    body.message,
                    state.ollama,
                    state.risk_action.current(),
                    rules=rules,
                    marks=body.marks,
                    override=body.override,
                    target=body.target,
                    reserved=reserved_text(loaded),
                )
            except OverrideRejected as error:
                await store.fail(conversation_id, work.token, error.code)
                raise HistoryError(error.code) from None
            except HistoryError as error:
                await store.fail(conversation_id, work.token, error.code)
                raise
            result_view = prepared.decision.result
            attachment = await attachment_for(
                state,
                state.ollama,
                rules,
                loaded,
                prepared.decision,
                prepared.original,
                will_answer=result_view.level in {"SAFE", "SENSITIVE"}
                or answers_locally(result_view, body.target),
                marks=propagated(work.conversation, body.message, body.marks),
            )
            await store.start(conversation_id, work.token)
            started = True
            request_id = secrets.token_hex(8)
            if prepared.overridden:
                # 出境前就記：供應商失敗時內容可能已送達，稽核不能依賴出境成功。
                # 稽核只記這幾欄；原文、標記片段、雜湊與確認詞一律不記。
                logging.getLogger("hybrid_gateway.request").info(
                    "id=%s override=true mode=%s original_reason=%s categories=%s route=%s instructions=%s",
                    request_id,
                    body.override.mode,
                    prepared.original_reason,
                    ",".join(prepared.decision.result.categories),
                    prepared.decision.result.route,
                    instructions_status(attachment, prepared.decision.result.route),
                )
            try:

                async def generate():
                    return await dispatch(
                        prepared.decision,
                        prepared.original,
                        body.target,
                        request.app.state.ollama,
                        vault=request.app.state.vault,
                        controls=request.app.state.provider_controls,
                        instructions=attachment,
                        language=request.app.state.answer_language.current(),
                    )

                if answers_locally(prepared.decision.result, body.target):
                    deadline.reschedule(None)
                    result = await store.run_with_lease(conversation_id, work.token, generate)
                else:
                    result = await generate()
            except DispatchFailure as error:
                audit_refusal(request_id, error.code, body.target.provider)
                await store.fail(conversation_id, work.token, error.code)
                raise HistoryError(error.code) from None
            except HistoryError as error:
                try:
                    await store.fail(conversation_id, work.token, error.code)
                except HistoryError:
                    pass
                raise
            result.spans = prepared.current_spans
            result.highlights = prepared.current_highlights
            completed = await store.complete(conversation_id, work.token, result, prepared.usage)
            return ConversationChatResponse(
                conversation_id=completed.conversation.id,
                revision=completed.conversation.revision,
                turn=completed.turn,
            )
    except TimeoutError:
        code = "REQUEST_OUTCOME_UNKNOWN" if started else "HISTORY_UNAVAILABLE"
        await store.fail(conversation_id, work.token, code)
        raise HistoryError(code) from None
