"""金鑰庫→分類→egress→真SDK的合成端到端驗收，不打真雲端。"""

import json
from pathlib import Path

import httpx
import httpx2
import pytest
import yaml
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from pydantic import SecretStr
from test_openai_provider import KEY, completion, install_transport

from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.vault import Vault


def local_handler(mode):
    def handler(request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(
                200, json={"details": {"format": "gguf"}, "model_info": {"general.architecture": "qwen3"}}
            )
        body = json.loads(request.content)
        if "format" not in body:
            value = "本地合成回答"
        elif mode == "failure":
            return httpx.Response(503)
        elif "injection" in body["format"]["properties"]:
            value = json.dumps({"injection": mode == "injection", "evidence": ""})
        else:
            value = json.dumps({"level": "SAFE", "categories": [], "reason": ""})
        return httpx.Response(
            200, json={"message": {"content": value}, "done": True, "prompt_eval_count": 100}
        )

    return handler


@pytest.fixture
def setup(tmp_path, monkeypatch):
    calls = []
    state = {"status": 200, "text": "合成回答"}

    def upstream(request):
        calls.append(request)
        if state["status"] != 200:
            return httpx2.Response(
                state["status"], json={"error": {"message": KEY, "type": "synthetic", "code": "synthetic"}}
            )
        if request.url.path == "/v1/models":
            return httpx2.Response(
                200,
                json={
                    "object": "list",
                    "data": [
                        {"id": "synthetic-model", "object": "model", "created": 0, "owned_by": "synthetic"}
                    ],
                },
            )
        return httpx2.Response(200, json=completion(state["text"]))

    install_transport(monkeypatch, upstream)
    vault = Vault(tmp_path / "vault.db", Fernet.generate_key())

    def make(mode="safe", configured=True, action="BLOCK"):
        if configured:
            vault.put("openai", SecretStr(KEY))
        app = create_app(
            web_dist=None,
            settings=Settings(_env_file=None, high_risk_action=action),
            vault=vault,
            ollama_transport=httpx.MockTransport(local_handler(mode)),
        )
        return TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1234))

    return make, calls, state


@pytest.mark.parametrize("text,route", [("說明彩虹", "CLOUD"), ("通知demo@example.org", "CLOUD_MASKED")])
def test_safe_and_masked_dispatch(setup, text, route):
    make, calls, state = setup
    if "@" in text:
        state["text"] = "通知〔遮罩_1〕"
    with make() as client:
        result = client.post(
            "/v1/chat", json={"message": text, "target": {"provider": "openai", "model": "synthetic-model"}}
        )
    assert result.status_code == 200 and result.json()["route"] == route
    assert len(calls) == 2 and calls[0].method == "GET"
    sent = json.loads(calls[1].content)["input"]
    assert sent.endswith("\n請搜尋網頁確認答案，附上至少一個實際 https 網頁來源。")
    if route == "CLOUD_MASKED":
        assert "demo@example.org" not in sent and "〔遮罩_1〕" in sent
        assert result.json()["answer"] == "通知demo@example.org"
    else:
        assert sent == text + "\n請搜尋網頁確認答案，附上至少一個實際 https 網頁來源。"


@pytest.mark.parametrize(
    "mode,text",
    [
        ("failure", "合成一般問題"),
        ("injection", "合成一般問題"),
        ("safe", "金鑰" + KEY),
        ("safe", "合約付款300元，每月交付5件。"),
    ],
)
@pytest.mark.parametrize("action", ["BLOCK", "LOCAL"])
def test_high_and_fault_zero_sdk_calls(setup, mode, text, action):
    make, calls, state = setup
    with make(mode=mode, action=action) as client:
        result = client.post(
            "/v1/chat", json={"message": text, "target": {"provider": "openai", "model": "synthetic-model"}}
        )
    assert result.status_code == 200 and result.json()["level"] == "HIGH_RISK"
    assert result.json()["route"] == action and calls == []


def test_metadata_contract_and_test_only_models(setup):
    make, calls, state = setup
    with make() as client:
        models = client.get("/v1/providers/openai/models")
        connected = client.post("/v1/providers/openai/test")
    assert models.status_code == connected.status_code == 200
    assert models.json() == {
        "provider": "openai",
        "models": [
            {
                "id": "synthetic-model",
                "tier": "other",
                "supported_reasoning_efforts": [],
                "default_reasoning_effort": None,
            }
        ],
    }
    assert connected.json() == {"provider": "openai", "connected": True}
    assert all(r.method == "GET" and r.url.path == "/v1/models" and not r.content for r in calls)
    contract = yaml.safe_load(
        (Path(__file__).resolve().parents[3] / "contracts/openapi.yaml").read_text(encoding="utf-8")
    )
    for path, method, result in [
        ("/v1/providers/{provider}/models", "get", models),
        ("/v1/providers/{provider}/test", "post", connected),
    ]:
        schema = contract["paths"][path][method]["responses"]["200"]["content"]["application/json"]["schema"]
        Draft202012Validator(schema | {"components": contract["components"]}).validate(result.json())
        assert result.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "path,method",
    [("/v1/providers/openai/models", "get"), ("/v1/providers/openai/test", "post"), ("/v1/chat", "post")],
)
def test_missing_key_zero_calls(setup, path, method):
    make, calls, state = setup
    with make(configured=False) as client:
        result = getattr(client, method)(
            path,
            **(
                {
                    "json": {
                        "message": "一般合成問題",
                        "target": {"provider": "openai", "model": "synthetic-model"},
                    }
                }
                if path == "/v1/chat"
                else {}
            ),
        )
    assert result.status_code == 409 and result.json() == {"code": "KEY_NOT_CONFIGURED"} and calls == []


@pytest.mark.parametrize("status", [401, 429, 500])
def test_upstream_errors_do_not_echo_key(setup, status, caplog):
    make, calls, state = setup
    state["status"] = status
    with make() as client:
        for path in ["/v1/providers/openai/models", "/v1/chat"]:
            result = (
                client.get(path)
                if path.endswith("models")
                else client.post(
                    path,
                    json={
                        "message": "一般合成問題",
                        "target": {"provider": "openai", "model": "synthetic-model"},
                    },
                )
            )
            assert result.status_code == 502 and result.json() == {"code": "PROVIDER_ERROR"}
            assert KEY not in result.text
    assert len(calls) == 2 and KEY not in caplog.text


def test_origin_provider_and_body_rejected_before_metadata(setup):
    make, calls, state = setup
    with make() as client:
        assert (
            client.get(
                "/v1/providers/openai/models", headers={"Origin": "https://invalid.example.test"}
            ).status_code
            == 403
        )
        assert client.get("/v1/providers/unknown/models").status_code == 422
        bad = client.post("/v1/providers/openai/test", json={"api_key": KEY, "message": "合成原文"})
        assert bad.status_code == 422 and KEY not in bad.text and "合成原文" not in bad.text
    assert calls == []


@pytest.mark.parametrize("path,method", [("models", "get"), ("test", "post")])
def test_metadata_unavailable_vault_zero_calls(setup, path, method):
    make, calls, state = setup
    with make() as client:
        client.app.state.vault = None
        result = getattr(client, method)(f"/v1/providers/openai/{path}")
    assert result.status_code == 503 and result.json() == {"code": "VAULT_UNAVAILABLE"}
    assert calls == []
