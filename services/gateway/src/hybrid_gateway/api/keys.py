"""金鑰 API 僅接收明文寫入，不提供明文讀取。"""

from typing import Literal

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from hybrid_gateway.master_key import VaultUnavailable
from hybrid_gateway.vault import KeyStatus

CloudProvider = Literal["openai", "gemini", "anthropic"]
router = APIRouter()


class KeyWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api_key: SecretStr = Field(min_length=20)

    @field_validator("api_key")
    @classmethod
    def no_whitespace(cls, value: SecretStr) -> SecretStr:
        if any(c.isspace() for c in value.get_secret_value()):
            raise ValueError("金鑰不得含空白")
        return value


class KeyList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keys: list[KeyStatus]


class KeyMediaGuard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and (
            (scope["method"] == "PUT" and scope["path"].startswith("/v1/keys/"))
            or (scope["method"] == "PATCH" and scope["path"] == "/v1/settings")
            or (scope["method"] == "PUT" and scope["path"] == "/v1/custom-instructions")
            or (scope["method"] == "PUT" and scope["path"] == "/v1/device-fit")
            or (scope["method"] == "PUT" and scope["path"] == "/v1/answer-language")
        ):
            values = [
                v.split(b";", 1)[0].strip().lower()
                for k, v in scope["headers"]
                if k.lower() == b"content-type"
            ]
            if values != [b"application/json"]:
                await JSONResponse({"code": "UNSUPPORTED_MEDIA_TYPE"}, status_code=415)(scope, receive, send)
                return
        await self.app(scope, receive, send)


def current_vault(request: Request):
    vault = request.app.state.vault
    if vault is None:
        raise VaultUnavailable()
    return vault


@router.get("/v1/keys", response_model=KeyList)
def list_keys(request: Request):
    return KeyList(keys=current_vault(request).list())


@router.put("/v1/keys/{provider}", response_model=KeyStatus)
def put_key(provider: CloudProvider, body: KeyWrite, request: Request):
    return current_vault(request).put(provider, body.api_key)


@router.delete("/v1/keys/{provider}", status_code=204)
def delete_key(provider: CloudProvider, request: Request):
    current_vault(request).delete(provider)
    return Response(status_code=204)
