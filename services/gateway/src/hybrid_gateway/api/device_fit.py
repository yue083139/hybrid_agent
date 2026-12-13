"""顯卡預算比例端點（device-fit-classifier D6）；同源與媒體型別防線在外層，錯誤本體只含 code。"""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StrictFloat, field_validator

from hybrid_gateway.device_fit_setting import InvalidRatio, SettingsUnavailable, checked_ratio

router = APIRouter()
NO_STORE = {"Cache-Control": "no-store"}


class DeviceFitUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    vram_budget_ratio: StrictFloat

    @field_validator("vram_budget_ratio")
    @classmethod
    def on_grid(cls, value: float) -> float:
        try:
            return checked_ratio(value)
        except InvalidRatio:
            raise ValueError("比例不合法") from None


def view(snapshot) -> dict:
    value, source = snapshot
    return {"vram_budget_ratio": value, "source": source}


@router.get("/v1/device-fit")
def current_device_fit(request: Request):
    return JSONResponse(view(request.app.state.device_fit.snapshot()), headers=NO_STORE)


@router.put("/v1/device-fit")
def update_device_fit(body: DeviceFitUpdate, request: Request):
    state = request.app.state
    try:
        snapshot = state.device_fit.update(body.vram_budget_ratio, available=state.settings_available)
    except SettingsUnavailable:
        return JSONResponse({"code": "SETTINGS_UNAVAILABLE"}, status_code=503, headers=NO_STORE)
    return JSONResponse(view(snapshot), headers=NO_STORE)
