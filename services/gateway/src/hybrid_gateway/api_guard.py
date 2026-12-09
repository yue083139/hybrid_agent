"""全域來源檢查與不回顯驗證錯誤；不信任轉送標頭。"""

import ipaddress

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


def origin_allowed(scope, settings) -> bool:
    try:
        if not ipaddress.ip_address(scope["client"][0]).is_loopback:
            return False
    except (KeyError, TypeError, ValueError):
        return False
    headers = scope.get("headers", [])
    hosts = [v.decode("latin-1") for k, v in headers if k.lower() == b"host"]
    origins = [v.decode("latin-1") for k, v in headers if k.lower() == b"origin"]
    return (
        len(hosts) == 1
        and hosts[0] in {f"127.0.0.1:{settings.gateway_port}", f"localhost:{settings.gateway_port}"}
        and (not origins or len(origins) == 1 and origins[0] in settings.origins)
    )


class OriginGuard:
    def __init__(self, app, settings):
        self.app, self.settings = app, settings

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"].startswith("/v1/"):
            if not origin_allowed(scope, self.settings):
                await JSONResponse({"code": "ORIGIN_REJECTED"}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


async def validation_no_echo(request, exc: RequestValidationError):
    known = {
        "body",
        "path",
        "query",
        "header",
        "message",
        "target",
        "provider",
        "model",
        "text",
        "api_key",
        "high_risk_action",
        "enabled",
        "vram_budget_ratio",
    }
    detail = []
    for error in exc.errors():
        loc = [part if type(part) is int or part in known else "<extra>" for part in error["loc"]]
        if error["type"] == "extra_forbidden":
            loc[-1] = "<extra>"
        detail.append({"loc": loc, "type": error["type"]})
    return JSONResponse({"detail": detail}, status_code=422)
