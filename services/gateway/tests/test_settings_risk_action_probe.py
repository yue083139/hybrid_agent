"""settings-risk-action 提案前探針：實錄高危處置設定的現況與倉外依賴行為。

斷言的是「現況」，不是驗收；實作輪改行為時，與新口徑衝突的斷言隨卡改寫並登記於 PR。
實作後改寫（tasks 2.7）：(b) PATCH 已成為寫入端點，改由 test_risk_action_setting 驗收，這裡只留 PUT／POST；
(g) 改 Settings 屬性不再影響路由（單一取值點），列舉外值不再 500。
全部合成資料；假金鑰為 sk- 後接全 0。
"""

import json

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError

from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings

FAKE_KEY = "sk-" + "0" * 48


def handler(request):
    if request.url.path == "/api/status":
        return httpx.Response(200, json={"cloud": {"disabled": True}})
    if request.url.path == "/api/show":
        return httpx.Response(
            200, json={"details": {"format": "gguf"}, "model_info": {"general.architecture": "qwen3"}}
        )
    body = json.loads(request.content)
    if "format" not in body:
        return httpx.Response(
            200, json={"message": {"content": "本地合成回答"}, "done": True, "prompt_eval_count": 10}
        )
    verdict = (
        {"injection": False, "evidence": ""}
        if "injection" in body["format"]["properties"]
        else {"level": "SAFE", "categories": [], "reason": ""}
    )
    return httpx.Response(
        200, json={"message": {"content": json.dumps(verdict)}, "done": True, "prompt_eval_count": 10}
    )


def client_for(settings, **kwargs):
    app = create_app(settings=settings, ollama_transport=httpx.MockTransport(handler))
    return TestClient(
        app,
        base_url="http://127.0.0.1:8000",
        client=kwargs.get("client", ("127.0.0.1", 1)),
        raise_server_exceptions=kwargs.get("raise_server_exceptions", True),
    )


def test_a_settings_get_reflects_env(monkeypatch):
    monkeypatch.setenv("HYBRID_HIGH_RISK_ACTION", "BLOCK")
    with client_for(Settings(_env_file=None)) as c:
        body = c.get("/v1/settings").json()
    print("[探針] (a) 環境變數 BLOCK 時 GET /v1/settings:", body)
    assert body["high_risk_action"] == "BLOCK"


@pytest.mark.parametrize("method", ["put", "post"])
def test_b_no_write_path(method):
    with client_for(Settings(_env_file=None)) as c:
        r = getattr(c, method)("/v1/settings", json={"high_risk_action": "BLOCK"})
        after = c.get("/v1/settings").json()["high_risk_action"]
    print(f"[探針] (b) {method.upper()} /v1/settings: status={r.status_code} 之後={after}")
    assert r.status_code == 405 and after == "LOCAL"


@pytest.mark.parametrize(
    "case,headers,client",
    [
        ("外來 Host", {"host": "evil.example:8000"}, ("127.0.0.1", 1)),
        ("外來 Origin", {"origin": "http://evil.example"}, ("127.0.0.1", 1)),
        ("非迴路來源", {}, ("192.0.2.10", 1)),
    ],
)
def test_c_origin_guard_covers_settings(case, headers, client):
    with client_for(Settings(_env_file=None), client=client) as c:
        get = c.get("/v1/settings", headers=headers)
        patch = c.patch("/v1/settings", headers=headers, json={"high_risk_action": "BLOCK"})
    print(f"[探針] (c) {case}: GET={get.status_code} {get.json()} PATCH={patch.status_code}")
    assert get.status_code == 403 and patch.status_code == 403


@pytest.mark.parametrize("value", ["ALLOW", "block", ""])
def test_d_invalid_env_raises_at_startup(monkeypatch, value):
    monkeypatch.setenv("HYBRID_HIGH_RISK_ACTION", value)
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)
    print(f"[探針] (d) 環境變數={value!r}: {type(error.value).__name__} 錯誤數={error.value.error_count()}")


def test_e_fields_set_distinguishes_env_from_default(monkeypatch, tmp_path):
    monkeypatch.delenv("HYBRID_HIGH_RISK_ACTION", raising=False)
    default = Settings(_env_file=None)
    monkeypatch.setenv("HYBRID_HIGH_RISK_ACTION", "LOCAL")
    from_env = Settings(_env_file=None)
    monkeypatch.delenv("HYBRID_HIGH_RISK_ACTION")
    env_file = tmp_path / "synthetic.env"
    env_file.write_text("HYBRID_HIGH_RISK_ACTION=BLOCK\n", encoding="utf-8")
    from_file = Settings(_env_file=env_file)
    kwarg = Settings(_env_file=None, high_risk_action="BLOCK")
    rows = {
        "預設": "high_risk_action" in default.model_fields_set,
        "環境變數（值同預設）": "high_risk_action" in from_env.model_fields_set,
        ".env 檔": "high_risk_action" in from_file.model_fields_set,
        "建構參數": "high_risk_action" in kwarg.model_fields_set,
    }
    print("[探針] (e) model_fields_set 含 high_risk_action:", rows)
    assert rows == {"預設": False, "環境變數（值同預設）": True, ".env 檔": True, "建構參數": True}


def test_f_assignment_bypasses_validator():
    settings = Settings(_env_file=None)
    settings.high_risk_action = "ALLOW"
    print("[探針] (f) 指派 ALLOW 後屬性值:", settings.high_risk_action)
    assert settings.high_risk_action == "ALLOW"


@pytest.mark.parametrize("action", ["LOCAL", "BLOCK", "ALLOW"])
def test_g_runtime_action_route_and_zero_egress(monkeypatch, action):
    from hybrid_gateway import egress

    calls = []

    async def cloud(*args, **kwargs):
        calls.append(args)
        return "禁止"

    monkeypatch.setattr(egress, "call_provider", cloud)
    settings = Settings(_env_file=None)
    # 列舉外的值在 ClassifyResponse 建構時拋例外；關掉轉拋以實錄使用者實際收到的狀態碼。
    with client_for(settings, raise_server_exceptions=False) as c:
        settings.high_risk_action = action
        r = c.post(
            "/v1/chat",
            json={"message": f"設定 {FAKE_KEY}", "target": {"provider": "openai", "model": "m"}},
        )
    shown = r.json() if r.status_code == 200 else {}
    print(
        f"[探針] (g) 執行期改 settings.high_risk_action={action}: status={r.status_code} "
        f"route={shown.get('route')} reason={shown.get('reason_code')} 雲端呼叫={len(calls)}"
    )
    assert calls == []
    # 實作後：Settings 屬性已不是取值來源，三個值都依 lifespan 讀到的預設 LOCAL 路由。
    assert (r.status_code, shown.get("route")) == (200, "LOCAL")


def test_h_fastapi_json_body_content_type():
    class Body(BaseModel):
        high_risk_action: str

    app = FastAPI()

    @app.patch("/x")
    def x(body: Body):
        return {"ok": body.high_risk_action}

    with TestClient(app) as c:
        rows = {}
        for ctype in ["application/json", "text/plain", None]:
            headers = {"content-type": ctype} if ctype else {}
            r = c.patch("/x", content=b'{"high_risk_action":"LOCAL"}', headers=headers)
            rows[ctype or "（無）"] = r.status_code
    print("[探針] (h) FastAPI JSON 本體依 Content-Type:", rows)
