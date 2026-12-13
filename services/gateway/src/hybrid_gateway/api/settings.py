"""設定端點；只收本機同源 JSON（OriginGuard 與 KeyMediaGuard 在外層），錯誤本體只含 code。"""

from typing import Literal

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from hybrid_gateway.runtime_settings import SettingLocked, SettingsUnavailable

router = APIRouter()
NO_STORE = {"Cache-Control": "no-store"}


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    high_risk_action: Literal["LOCAL", "BLOCK"]


def view(state) -> dict:
    action, source = state.risk_action.snapshot()
    return {
        "high_risk_action": action,
        "high_risk_action_source": source,
        "classifier_model": state.settings.ollama_classifier_model,
    }


@router.get("/v1/settings")
def current_settings(request: Request):
    return view(request.app.state)


@router.patch("/v1/settings")
def update_settings(body: SettingsUpdate, request: Request):
    state = request.app.state
    try:
        state.risk_action.update(body, available=state.settings_available)
    except SettingLocked:
        return JSONResponse({"code": "SETTING_LOCKED"}, status_code=409, headers=NO_STORE)
    except SettingsUnavailable:
        return JSONResponse({"code": "SETTINGS_UNAVAILABLE"}, status_code=503, headers=NO_STORE)
    return JSONResponse(view(state), headers=NO_STORE)
