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
