"""自訂指示端點（custom-instructions D4、D9、D10）；只收本機同源 JSON，錯誤本體只含 code。

日誌只記啟用狀態、等級、原因碼與類別；指示文字、字數、雜湊與標示位置一律不記。
"""

import logging
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import Field, field_validator

from hybrid_gateway.api.keys import current_vault
from hybrid_gateway.api.rules import load_rules
from hybrid_gateway.instructions import cache_key, judge
from hybrid_gateway.models import Category, Highlight, Level, Reason, Span, StrictModel
from hybrid_gateway.vault import INSTRUCTIONS_LIMIT

router = APIRouter()
NO_STORE = {"Cache-Control": "no-store"}
log = logging.getLogger("hybrid_gateway.instructions")


class CustomInstructionsWrite(StrictModel):
    text: Annotated[str, Field(min_length=1, max_length=INSTRUCTIONS_LIMIT)]
    enabled: bool

    @field_validator("text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("指示不得只含空白")
        return value


class InstructionsVerdict(StrictModel):
    level: Level
    reason_code: Reason
    categories: list[Category]
    spans: list[Span]
    highlights: list[Highlight]


class CustomInstructions(StrictModel):
    text: str
    enabled: bool
    updated_at: datetime
    verdict: InstructionsVerdict | None


def summary(result) -> InstructionsVerdict | None:
    if result is None:
        return None
    return InstructionsVerdict(**result.model_dump(exclude={"route"}))


def body(record, result) -> dict:
    view = CustomInstructions(
        text=record.text, enabled=record.enabled, updated_at=record.updated_at, verdict=summary(result)
    )
    return view.model_dump(mode="json")


@router.get("/v1/custom-instructions")
def read_instructions(request: Request):
    state = request.app.state
    record = current_vault(request).get_instructions()
    if record is None:
        return JSONResponse({"code": "INSTRUCTIONS_NOT_SET"}, status_code=404, headers=NO_STORE)
    cached = state.instructions_cache.get(cache_key(record.text, load_rules(state)))
    return JSONResponse(body(record, cached), headers=NO_STORE)


@router.put("/v1/custom-instructions")
async def write_instructions(payload: CustomInstructionsWrite, request: Request):
    state = request.app.state
    record = current_vault(request).put_instructions(payload.text, payload.enabled)
    state.instructions_cache.clear()
    result = await judge(record.text, state.ollama, load_rules(state), state.instructions_cache)
    log.info(
        "instructions updated enabled=%s level=%s reason_code=%s categories=%s",
        record.enabled,
        result.level,
        result.reason_code,
        ",".join(result.categories),
    )
    return JSONResponse(body(record, result), headers=NO_STORE)


@router.delete("/v1/custom-instructions", status_code=204)
def delete_instructions(request: Request):
    current_vault(request).delete_instructions()
    request.app.state.instructions_cache.clear()
    log.info("instructions deleted")
    return Response(status_code=204)
