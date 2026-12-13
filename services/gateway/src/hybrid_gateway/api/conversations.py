"""同源會話入口；客戶端不能提供歷史或內部 reservation。"""

import asyncio
import logging
import secrets
from dataclasses import dataclass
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
from hybrid_gateway.egress import DispatchFailure, answers_locally, dispatch, prepare_stream, run_stream
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.history_key import acquire_history_key
from hybrid_gateway.instructions import attachment_for, instructions_status, read_instructions, reserved_text
from hybrid_gateway.provider_controls import audit_refusal
from hybrid_gateway.risk import OverrideRejected
from hybrid_gateway.streaming import StreamFailure, done_only, generation_response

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


@dataclass
class TurnPrep:
    prepared: object
    attachment: object
    request_id: str


async def prepare_turn(request, conversation_id, body: ConversationChat, store, work) -> TurnPrep:
    """JSON 與串流會話入口共用的前置流程：判定、覆寫、指示、轉 started、覆寫稽核（streaming-replies D1）。"""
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
        will_answer=result_view.level in {"SAFE", "SENSITIVE"} or answers_locally(result_view, body.target),
        marks=propagated(work.conversation, body.message, body.marks),
    )
    await store.start(conversation_id, work.token)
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
    return TurnPrep(prepared, attachment, request_id)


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
            turn = await prepare_turn(request, conversation_id, body, store, work)
            started = True
            prepared, attachment = turn.prepared, turn.attachment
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
                    )

                if answers_locally(prepared.decision.result, body.target):
                    deadline.reschedule(None)
                    result = await store.run_with_lease(conversation_id, work.token, generate)
                else:
                    result = await generate()
            except DispatchFailure as error:
                audit_refusal(turn.request_id, error.code, body.target.provider)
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


async def _fail_quietly(store, conversation_id, token, code):
    try:
        await store.fail(conversation_id, token, code)
    except HistoryError:
        pass


@router.post("/{conversation_id}/chat/stream", response_model=None)
async def chat_stream(conversation_id: UUIDText, body: ConversationChat, request: Request):
    """前置流程與出境前置檢查都在 200 之前；之後的生成跑在獨立工作，
    斷線即停止並保存已釋出部分（D1、D5、D6）。"""
    store = store_for(request)
    work = await store.reserve(conversation_id, body)
    if work.token is None:
        return done_only(
            ConversationChatResponse(
                conversation_id=work.conversation.id, revision=work.conversation.revision, turn=work.turn
            ).model_dump(mode="json")
        )
    state = request.app.state
    started = False
    try:
        async with asyncio.timeout(240) as deadline:
            turn = await prepare_turn(request, conversation_id, body, store, work)
            started = True
            prepared = turn.prepared
            try:
                plan = await prepare_stream(
                    prepared.decision,
                    prepared.original,
                    body.target,
                    vault=state.vault,
                    controls=state.provider_controls,
                    instructions=turn.attachment,
                )
            except DispatchFailure as error:
                audit_refusal(turn.request_id, error.code, body.target.provider)
                await store.fail(conversation_id, work.token, error.code)
                raise HistoryError(error.code) from None
            when = deadline.when()
    except TimeoutError:
        code = "REQUEST_OUTCOME_UNKNOWN" if started else "HISTORY_UNAVAILABLE"
        await store.fail(conversation_id, work.token, code)
        raise HistoryError(code) from None
    local = answers_locally(prepared.decision.result, body.target)

    async def generation(sink, stop):
        async def generate():
            return await run_stream(
                plan, body.target, state.ollama, controls=state.provider_controls, sink=sink, stop=stop
            )

        try:
            if local:
                result = await store.run_with_lease(conversation_id, work.token, generate)
            else:
                # 承接 200 之前已用掉的時間，總期限同 JSON 入口 240 秒（D5）。
                async with asyncio.timeout_at(when):
                    result = await generate()
        except TimeoutError:
            await _fail_quietly(store, conversation_id, work.token, "REQUEST_OUTCOME_UNKNOWN")
            return "error", {"code": "REQUEST_OUTCOME_UNKNOWN"}
        except DispatchFailure as error:
            audit_refusal(turn.request_id, error.code, body.target.provider)
            await _fail_quietly(store, conversation_id, work.token, error.code)
            return "error", {"code": error.code}
        except (StreamFailure, HistoryError) as error:
            await _fail_quietly(store, conversation_id, work.token, error.code)
            return "error", {"code": error.code}
        result.spans = prepared.current_spans
        result.highlights = prepared.current_highlights
        try:
            completed = await store.complete(conversation_id, work.token, result, prepared.usage)
        except HistoryError as error:
            return "error", {"code": error.code}
        if result.stopped:
            logging.getLogger("hybrid_gateway.request").info(
                "id=%s stream=true stopped=true route=%s", turn.request_id, result.route
            )
        return "done", ConversationChatResponse(
            conversation_id=completed.conversation.id,
            revision=completed.conversation.revision,
            turn=completed.turn,
        ).model_dump(mode="json")

    return generation_response(request.app, generation)
