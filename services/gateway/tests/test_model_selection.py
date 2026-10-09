import asyncio
import json

import httpx2
import pytest
from pydantic import SecretStr, ValidationError

from hybrid_gateway import models, providers

KEY = "sk-" + "0" * 32


def test_contract_models_and_exact_curated_defaults():
    item = models.ProviderModel(
        id="gpt-6.1-sol",
        tier="primary",
        supported_reasoning_efforts=["medium"],
        default_reasoning_effort="medium",
    )
    assert item.model_dump() == {
        "id": "gpt-6.1-sol",
        "tier": "primary",
        "supported_reasoning_efforts": ["medium"],
        "default_reasoning_effort": "medium",
    }
    assert providers.CURATED_MODELS == {
        "openai": {"gpt-6.1-sol": "medium"},
        "gemini": {"gemini-3.8-flash": "medium"},
        "anthropic": {"claude-sonnet-5-5": "medium"},
    }


def test_ollama_and_unsupported_effort_are_rejected():
    with pytest.raises(ValidationError):
        models.Target(provider="ollama", model="qwen3:4b", reasoning_effort="medium")
    with pytest.raises(ValidationError):
        models.Target(provider="openai", model="gpt-6.1-sol", reasoning_effort="high")


def test_openai_medium_is_sent_as_reasoning_effort(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        if request.url.path == "/v1/models":
            return httpx2.Response(
                200,
                json={
                    "object": "list",
                    "data": [{"id": "gpt-6.1-sol", "object": "model", "created": 0, "owned_by": "synthetic"}],
                },
            )
        body = json.loads(request.content)
        assert body["reasoning"] == {"effort": "medium"}
        return httpx2.Response(
            200,
            json={
                "id": "resp_0",
                "object": "response",
                "created_at": 0,
                "status": "completed",
                "model": "gpt-6.1-sol",
                "output": [
                    {
                        "id": "msg_0",
                        "type": "message",
                        "role": "assistant",
                        "status": "completed",
                        "content": [{"type": "output_text", "text": "合成回答", "annotations": []}],
                    }
                ],
            },
        )

    original = httpx2.AsyncClient
    monkeypatch.setattr(
        providers,
        "_http_client",
        lambda: original(transport=httpx2.MockTransport(handler), trust_env=False, follow_redirects=False),
    )
    answer = asyncio.run(
        providers.call_provider(
            "openai", "gpt-6.1-sol", "合成問題", SecretStr(KEY), reasoning_effort="medium"
        )
    )
    assert answer.text == "合成回答" and len(calls) == 2


@pytest.mark.parametrize(
    "provider,model", [("gemini", "gemini-3.8-flash"), ("anthropic", "claude-sonnet-5-5")]
)
def test_additional_provider_medium_mapping_is_declared(provider, model):
    assert providers.reasoning_parameters(provider, model, "medium") in (
        {"thinking_level": "medium"},
        {"output_config": {"effort": "medium"}},
    )
