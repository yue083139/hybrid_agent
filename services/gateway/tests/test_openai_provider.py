"""真 SDK、合成 HTTP 回應：固定出境、資料最小化與安全錯誤。"""

import asyncio
import json
import logging

import httpx2
import pytest
from pydantic import SecretStr

from hybrid_gateway import providers

KEY = "sk-" + "0" * 32


def model_page(ids=("synthetic-model",)):
    return {
        "object": "list",
        "data": [{"id": value, "object": "model", "created": 0, "owned_by": "synthetic"} for value in ids],
    }


def completion(text="合成回答", status="completed"):
    return {
        "id": "resp_0",
        "object": "response",
        "created_at": 0,
        "status": status,
        "model": "synthetic-model",
        "output": [
            {
                "id": "msg_0",
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [{"type": "output_text", "text": text, "annotations": []}],
            }
        ],
    }


def install_transport(monkeypatch, handler):
    original = httpx2.AsyncClient
    monkeypatch.setattr(
        providers,
        "_http_client",
        lambda: original(
            transport=httpx2.MockTransport(handler), trust_env=False, follow_redirects=False, timeout=10
        ),
        raising=False,
    )


def test_response_wire_and_no_sensitive_logs(monkeypatch, caplog):
    calls = []
    message = "合成使用者問題甲"

    def handler(request):
        calls.append(request)
        if request.url.path == "/v1/models":
            return httpx2.Response(200, json=model_page())
        assert request.url == "https://api.openai.com/v1/responses"
        assert request.headers["authorization"] == "Bearer " + KEY
        assert "OpenAI-Organization" not in request.headers and "OpenAI-Project" not in request.headers
        assert json.loads(request.content) == {
            "model": "synthetic-model",
            "input": message,
            "store": False,
            "stream": False,
            "max_output_tokens": 4096,
        }
        return httpx2.Response(200, json=completion())

    install_transport(monkeypatch, handler)
    monkeypatch.setenv("OPENAI_BASE_URL", "https://invalid.example.test")
    monkeypatch.setenv("OPENAI_ORG_ID", "synthetic-other-org")
    monkeypatch.setenv("OPENAI_PROJECT_ID", "synthetic-other-project")
    with caplog.at_level(logging.DEBUG):
        assert (
            asyncio.run(providers.call_provider("openai", "synthetic-model", message, SecretStr(KEY)))
            == providers.ProviderAnswer("合成回答")
        )
    assert len(calls) == 2 and KEY not in caplog.text and message not in caplog.text


@pytest.mark.parametrize("status", [401, 429, 500, 503, 307])
def test_error_redirect_and_no_retry(monkeypatch, status):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx2.Response(
            status,
            headers={"location": "https://invalid.example.test"},
            json={"error": {"message": KEY, "type": "synthetic", "code": "synthetic"}},
        )

    install_transport(monkeypatch, handler)
    with pytest.raises(Exception) as caught:
        asyncio.run(providers.call_provider("openai", "synthetic-model", "合成問題", SecretStr(KEY)))
    assert str(caught.value) == "PROVIDER_ERROR" and len(calls) == 1


@pytest.mark.parametrize(
    "text,status", [("", "completed"), ("  ", "completed"), ("合成截斷", "incomplete"), (KEY, "completed")]
)
def test_empty_partial_and_key_echo_are_rejected(monkeypatch, text, status):
    install_transport(
        monkeypatch,
        lambda request: httpx2.Response(
            200, json=model_page() if request.method == "GET" else completion(text, status)
        ),
    )
    with pytest.raises(Exception, match="^PROVIDER_ERROR$"):
        asyncio.run(providers.call_provider("openai", "synthetic-model", "一般合成問題", SecretStr(KEY)))


def test_transport_timeout_sanitized(monkeypatch):
    def fail(request):
        if request.method == "GET":
            return httpx2.Response(200, json=model_page())
        raise httpx2.ReadTimeout(KEY, request=request)

    install_transport(monkeypatch, fail)
    with pytest.raises(Exception, match="^PROVIDER_ERROR$"):
        asyncio.run(providers.call_provider("openai", "synthetic-model", "一般合成問題", SecretStr(KEY)))


@pytest.mark.parametrize("provider", ["ollama", "unknown"])
def test_unimplemented_provider_never_opens_client(monkeypatch, provider):
    calls = []
    install_transport(monkeypatch, lambda request: calls.append(request))
    with pytest.raises(Exception, match="^PROVIDER_ERROR$"):
        asyncio.run(providers.call_provider(provider, "synthetic-model", "一般合成問題", SecretStr(KEY)))
    assert calls == []


def test_http_client_disables_environment_and_redirects():
    async def run():
        async with providers._http_client() as client:
            assert client._trust_env is False and client.follow_redirects is False

    asyncio.run(run())


def test_unlisted_target_never_sends_model_as_user_data(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        if request.method == "GET":
            return httpx2.Response(200, json={"object": "list", "data": []})
        return httpx2.Response(200, json=completion())

    install_transport(monkeypatch, handler)
    with pytest.raises(Exception, match="^PROVIDER_ERROR$"):
        asyncio.run(providers.call_provider("openai", KEY, "一般合成問題", SecretStr(KEY)))
    assert len(calls) == 1 and calls[0].method == "GET" and not calls[0].content


def test_model_list_cannot_echo_key(monkeypatch):
    install_transport(monkeypatch, lambda request: httpx2.Response(200, json=model_page([KEY])))
    with pytest.raises(Exception, match="^PROVIDER_ERROR$"):
        asyncio.run(providers.list_provider_models("openai", SecretStr(KEY)))


@pytest.mark.parametrize("operation,setting", [("chat", "CHAT_TIMEOUT"), ("metadata", "METADATA_TIMEOUT")])
def test_entire_operation_deadline(monkeypatch, operation, setting):
    async def delayed(request):
        await asyncio.sleep(0.1)
        return httpx2.Response(200, json=model_page())

    install_transport(monkeypatch, delayed)
    monkeypatch.setattr(providers, setting, 0.005)
    with pytest.raises(Exception, match="^PROVIDER_ERROR$"):
        asyncio.run(
            providers.call_provider("openai", "synthetic-model", "合成普通問題", SecretStr(KEY))
            if operation == "chat"
            else providers.list_provider_models("openai", SecretStr(KEY))
        )
