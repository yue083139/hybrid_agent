"""金鑰庫與兩家 SDK 的合成端到端驗收，故障必須零出境。"""

import json
from pathlib import Path

import httpx
import pytest
import yaml
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from pydantic import SecretStr
from test_additional_cloud_provider import KEY, completion, install_transport, model_page, response
from test_openai_endpoints import local_handler

from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.vault import Vault


@pytest.fixture(params=["gemini", "anthropic"])
def setup(request, tmp_path, monkeypatch):
    provider = request.param
    calls = []
    state = {"text": "合成回答"}

    def upstream(req):
        calls.append(req)
        return response(
            provider,
            json=model_page(provider) if req.method == "GET" else completion(provider, state["text"]),
        )

    install_transport(monkeypatch, provider, upstream)
    vault = Vault(tmp_path / "vault.db", Fernet.generate_key())

    def make(mode="safe", configured=True, action="BLOCK"):
        if configured:
            vault.put(provider, SecretStr(KEY))
        app = create_app(
            web_dist=None,
            settings=Settings(_env_file=None, high_risk_action=action),
            vault=vault,
            ollama_transport=httpx.MockTransport(local_handler(mode)),
        )
        return TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1234))

    return provider, make, calls, state


@pytest.mark.parametrize("text,route", [("說明彩虹", "CLOUD"), ("通知demo@example.test", "CLOUD_MASKED")])
def test_safe_masked_and_restored(setup, text, route):
    provider, make, calls, state = setup
    if route == "CLOUD_MASKED":
        state["text"] = "通知〔遮罩_1〕"
    with make() as client:
        result = client.post(
            "/v1/chat", json={"message": text, "target": {"provider": provider, "model": "synthetic-model"}}
        )
    assert result.status_code == 200 and result.json()["route"] == route
    assert len(calls) == 2 and calls[0].method == "GET"
    sent = json.loads(calls[1].content)
    value = (
        sent["contents"][0]["parts"][0]["text"] if provider == "gemini" else sent["messages"][0]["content"]
    )
    assert value == ("通知〔遮罩_1〕" if route == "CLOUD_MASKED" else text)
    assert result.json()["answer"] == (text if route == "CLOUD_MASKED" else "合成回答")


@pytest.mark.parametrize(
    "mode,text",
    [("failure", "一般合成問題"), ("injection", "一般合成問題"), ("safe", "合約付款300元，每月交付5件。")],
)
@pytest.mark.parametrize("action", ["BLOCK", "LOCAL"])
def test_high_and_fault_zero_get_post(setup, mode, text, action):
    provider, make, calls, _ = setup
    with make(mode=mode, action=action) as client:
        result = client.post(
            "/v1/chat", json={"message": text, "target": {"provider": provider, "model": "synthetic-model"}}
        )
    assert result.status_code == 200 and result.json()["level"] == "HIGH_RISK"
    assert result.json()["route"] == action and calls == []


def test_metadata_contract(setup):
    provider, make, calls, _ = setup
    contract = yaml.safe_load(
        (Path(__file__).resolve().parents[3] / "contracts/openapi.yaml").read_text(encoding="utf-8")
    )
    with make() as client:
        for suffix, method, expected in [
            (
                "models",
                "get",
                {
                    "provider": provider,
                    "models": [
                        {
                            "id": "synthetic-model",
                            "tier": "other",
                            "supported_reasoning_efforts": [],
                            "default_reasoning_effort": None,
                        }
                    ],
                },
            ),
            ("test", "post", {"provider": provider, "connected": True}),
        ]:
            result = getattr(client, method)(f"/v1/providers/{provider}/{suffix}")
            assert result.status_code == 200 and result.json() == expected
            schema = contract["paths"][f"/v1/providers/{{provider}}/{suffix}"][method]["responses"]["200"][
                "content"
            ]["application/json"]["schema"]
            Draft202012Validator(schema | {"components": contract["components"]}).validate(result.json())
            assert result.headers["cache-control"] == "no-store"
    assert len(calls) == 2 and all(r.method == "GET" and not r.content for r in calls)


@pytest.mark.parametrize("operation", ["models", "test", "chat"])
@pytest.mark.parametrize(
    "fault,status,code", [("missing", 409, "KEY_NOT_CONFIGURED"), ("vault", 503, "VAULT_UNAVAILABLE")]
)
def test_key_faults_zero_calls(setup, operation, fault, status, code):
    provider, make, calls, _ = setup
    with make(configured=fault != "missing") as client:
        if fault == "vault":
            client.app.state.vault = None
        result = (
            client.post(
                "/v1/chat",
                json={
                    "message": "一般合成問題",
                    "target": {"provider": provider, "model": "synthetic-model"},
                },
            )
            if operation == "chat"
            else getattr(client, "get" if operation == "models" else "post")(
                f"/v1/providers/{provider}/{operation}"
            )
        )
    assert result.status_code == status and result.json() == {"code": code} and calls == []


def test_origin_unknown_and_nonempty_body_rejected(setup):
    provider, make, calls, _ = setup
    with make() as client:
        assert (
            client.get(
                f"/v1/providers/{provider}/models", headers={"Origin": "https://invalid.example.test"}
            ).status_code
            == 403
        )
        assert client.get("/v1/providers/unknown/models").status_code == 422
        result = client.post(f"/v1/providers/{provider}/test", json={"api_key": KEY, "message": "合成原文"})
        assert result.status_code == 422 and KEY not in result.text and "合成原文" not in result.text
    assert calls == []
