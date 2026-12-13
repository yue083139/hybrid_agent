"""偏好回答語言端點；只回列舉，句子本身不經 API 揭露（answer-language D1、D2）。"""

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from hybrid_gateway.runtime_settings import SettingsUnavailable

router = APIRouter()
NO_STORE = {"Cache-Control": "no-store"}


class AnswerLanguageWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: Literal["NONE", "ZH_HANT", "ZH_HANS", "EN"]


def view(state) -> dict:
    language, source = state.answer_language.snapshot()
    return {"language": language, "source": source}


@router.get("/v1/answer-language")
def current_language(request: Request):
    return JSONResponse(view(request.app.state), headers=NO_STORE)


@router.put("/v1/answer-language")
def update_language(body: AnswerLanguageWrite, request: Request):
    state = request.app.state
    try:
        state.answer_language.update(body.language, available=state.settings_available)
    except SettingsUnavailable:
        return JSONResponse({"code": "SETTINGS_UNAVAILABLE"}, status_code=503, headers=NO_STORE)
    return JSONResponse(view(state), headers=NO_STORE)
