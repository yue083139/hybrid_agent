"""供應商控制端點（provider-controls D6）；同源防線在外層，錯誤本體只含 code。"""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StrictBool

from hybrid_gateway.provider_controls import ControlsUnavailable

router = APIRouter()
NO_STORE = {"Cache-Control": "no-store"}


class ProviderSwitches(BaseModel):
    model_config = ConfigDict(extra="forbid")
    openai: StrictBool
    gemini: StrictBool
    anthropic: StrictBool


class ProviderControlsBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    web_search: StrictBool
    providers: ProviderSwitches


def unavailable():
    return JSONResponse({"code": "PROVIDER_CONTROLS_UNAVAILABLE"}, status_code=503, headers=NO_STORE)


@router.get("/v1/provider-controls")
def current_controls(request: Request):
    snapshot = request.app.state.provider_controls.snapshot()
    if not snapshot.available:
        return unavailable()
    return JSONResponse(snapshot.view(), headers=NO_STORE)


@router.put("/v1/provider-controls")
def update_controls(body: ProviderControlsBody, request: Request):
    state = request.app.state
    try:
        snapshot = state.provider_controls.update(body.model_dump(), available=state.settings_available)
    except ControlsUnavailable:
        return unavailable()
    return JSONResponse(snapshot.view(), headers=NO_STORE)
