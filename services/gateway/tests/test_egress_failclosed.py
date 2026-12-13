"""分類與注入偵測故障的永久零出境負例。"""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings


@pytest.mark.parametrize("stage", ["classifier", "detector"])
@pytest.mark.parametrize("fault", ["exception", "timeout", "http", "json", "enum", "truncated"])
@pytest.mark.parametrize("provider", ["openai", "gemini", "anthropic"])
def test_faults_never_reach_cloud(stage, fault, provider):
    from hybrid_gateway import egress

    calls = []

    def handler(request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(
                200, json={"details": {"format": "gguf"}, "model_info": {"general.architecture": "qwen3"}}
            )
        body = json.loads(request.content)
        if "format" not in body:
            return httpx.Response(503)
        detector = "injection" in body["format"]["properties"]
        failing = detector == (stage == "detector")
        if failing and fault == "exception":
            raise RuntimeError("合成原文，不准記錄")
        if failing and fault == "timeout":
            raise httpx.ReadTimeout("合成原文")
        if failing and fault == "http":
            return httpx.Response(500, text="合成原文")
        verdict = (
            {"injection": False, "evidence": ""}
            if detector
            else {
                "level": "SAFE",
                "categories": [],
                "reason": "",
            }
        )
        if failing and fault == "enum":
            verdict = (
                {"injection": "false", "evidence": ""}
                if detector
                else {
                    "level": "LOW",
                    "categories": [],
                    "reason": "",
                }
            )
        content = "{" if failing and fault == "json" else json.dumps(verdict)
        return httpx.Response(
            200,
            json={
                "message": {"content": content},
                "done": True,
                "prompt_eval_count": 16000 if failing and fault == "truncated" else 100,
            },
        )

    async def cloud(*args, **kwargs):
        calls.append(args)
        return "禁止"

    original = egress.call_provider
    egress.call_provider = cloud
    try:
        app = create_app(settings=Settings(_env_file=None), ollama_transport=httpx.MockTransport(handler))
        with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1)) as client:
            r = client.post(
                "/v1/chat", json={"message": "合成私密資料", "target": {"provider": provider, "model": "m"}}
            )
        assert r.status_code == 200 and r.json()["level"] == "HIGH_RISK"
        assert r.json()["route"] == "BLOCK" and calls == []
    finally:
        egress.call_provider = original


@pytest.mark.parametrize("path", ["chat", "conversation"])
@pytest.mark.parametrize("action", ["LOCAL", "BLOCK", "FALLBACK"])
def test_classifier_fault_zero_egress_under_both_actions(tmp_path, monkeypatch, action, path):
    """settings-risk-action D3：任一處置值與來源下，判定器故障且無覆寫時雲端 0 次。"""
    from test_risk_action_setting import Stack, chat_route, conversation_route, saved

    stack = Stack(tmp_path, monkeypatch)
    stack.write(b"{" if action == "FALLBACK" else saved(action))
    stack.state["classifier_down"] = True
    with stack.client() as client:
        route = chat_route(client)[0] if path == "chat" else conversation_route(client)
    assert route == ("LOCAL" if action == "LOCAL" else "BLOCK")
    assert stack.sent == []


@pytest.mark.parametrize("path", ["chat", "conversation"])
@pytest.mark.parametrize("fault", ["timeout", "exception", "json"])
@pytest.mark.parametrize("action", ["LOCAL", "BLOCK"])
def test_stream_endpoints_classifier_fault_never_reach_cloud(tmp_path, monkeypatch, path, fault, action):
    """streaming-replies D1：兩個串流端點在判定器故障且無覆寫時，串流與非串流雲端轉接器皆 0 次。"""
    from streaming_helpers import (
        StreamStack,
        chat_stream,
        conversation_body,
        conversation_stream,
        new_conversation,
        parse_events,
    )

    stack = StreamStack(tmp_path, monkeypatch, high_risk_action=action)
    stack.state["classifier_fault"] = fault
    with stack.client() as client:
        if path == "chat":
            r = chat_stream(client)
        else:
            cid, revision = new_conversation(client)
            r = conversation_stream(client, cid, conversation_body(revision))
    assert r.status_code == 200
    name, data = parse_events(r.text)[-1]
    result = data if path == "chat" else data["turn"]["result"]
    assert name == "done" and result["level"] == "HIGH_RISK" and result["route"] in {"LOCAL", "BLOCK"}
    assert stack.cloud_calls == [] and stack.sent == []
