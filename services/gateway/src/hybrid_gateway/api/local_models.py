"""本機模型清單端點（local-model-picker D1）；同源防線在外層，錯誤本體只含 code、例外不寫日誌。"""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from hybrid_gateway.local_models import Unavailable, local_models

router = APIRouter()
NO_STORE = {"Cache-Control": "no-store"}


@router.get("/v1/local-models")
async def list_local_models(request: Request):
    # 沿用已驗證只連迴環、不採環境代理、不追蹤轉址的客戶端，不另開。
    try:
        models = await local_models(request.app.state.ollama.client)
    except Unavailable:
        return JSONResponse({"code": "LOCAL_MODELS_UNAVAILABLE"}, status_code=503, headers=NO_STORE)
    return JSONResponse({"models": models}, headers=NO_STORE)
