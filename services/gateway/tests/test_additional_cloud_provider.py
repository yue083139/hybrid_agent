"""兩家官方 SDK 的合成線路與錯誤負例；禁止真雲端呼叫。"""

import asyncio
import json
import logging
import warnings

import httpx
import httpx2
import pytest
from pydantic import SecretStr

from hybrid_gateway import providers

KEY = "0" * 32
PROVIDERS = ["gemini", "anthropic"]


def model_page(provider, ids=("synthetic-model",), token=None):
    if provider == "gemini":
        body = {
            "models": [
                {"name": "models/" + value, "supportedGenerationMethods": ["generateContent"]}
                for value in ids
            ]
        }
        if token is not None:
            body["nextPageToken"] = token
        return body
    return {
        "data": [
            {"id": value, "display_name": "合成模型", "type": "model", "created_at": "2026-01-01T00:00:00Z"}
            for value in ids
        ],
        "has_more": token is not None,
        "first_id": ids[0] if ids else None,
        "last_id": token,
    }


def completion(provider, text="合成回答", stop=None):
    if provider == "gemini":
        return {
            "candidates": [
                {"content": {"parts": [{"text": text}], "role": "model"}, "finishReason": stop or "STOP"}
            ]
        }
    return {
        "id": "msg_0",
        "type": "message",
        "role": "assistant",
        "model": "synthetic-model",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop or "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }


def response(provider, status=200, **kwargs):
    return (httpx.Response if provider == "gemini" else httpx2.Response)(status, **kwargs)


def install_transport(monkeypatch, provider, handler):
    clients = []
    module = httpx if provider == "gemini" else httpx2
    hooks = {"response": [providers._validate_gemini_model_response]} if provider == "gemini" else {}

    def factory():
        client = module.AsyncClient(
            transport=module.MockTransport(handler),
            trust_env=False,
            follow_redirects=False,
            timeout=10,
            event_hooks=hooks,
        )
        clients.append(client)
        return client

    monkeypatch.setattr(
        providers, "_gemini_http_client" if provider == "gemini" else "_http_client", factory, raising=False
    )
    return clients


@pytest.mark.parametrize("provider", PROVIDERS)
def test_wire_hostile_environment_and_resource_close(monkeypatch, caplog, provider):
    calls = []
    message = "合成一般問題甲"

    def handler(request):
        calls.append(request)
        host = "generativelanguage.googleapis.com" if provider == "gemini" else "api.anthropic.com"
        assert request.url.host == host and KEY not in str(request.url)
        assert request.headers["x-goog-api-key" if provider == "gemini" else "x-api-key"] == KEY
        if request.method == "GET":
            assert not request.content
            return response(provider, json=model_page(provider))
        payload = json.loads(request.content)
        if provider == "gemini":
            assert request.url.path == "/v1beta/models/synthetic-model:generateContent"
            assert payload == {
                "contents": [{"parts": [{"text": message}], "role": "user"}],
                "generationConfig": {"maxOutputTokens": 4096},
            }
        else:
            assert request.url.path == "/v1/messages"
            assert payload == {
                "model": "synthetic-model",
                "max_tokens": 4096,
                "stream": False,
                "messages": [{"role": "user", "content": message}],
            }
        return response(provider, json=completion(provider))

    clients = install_transport(monkeypatch, provider, handler)
    for name in [
        "ANTHROPIC_BASE_URL",
        "GOOGLE_GEMINI_BASE_URL",
        "GOOGLE_VERTEX_BASE_URL",
        "HTTPS_PROXY",
        "HTTP_PROXY",
    ]:
        monkeypatch.setenv(name, "https://invalid.example.test")
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "true")
    monkeypatch.setenv("GOOGLE_GENAI_USE_ENTERPRISE", "true")
    with caplog.at_level(logging.DEBUG):
        assert (
            asyncio.run(providers.call_provider(provider, "synthetic-model", message, SecretStr(KEY)))
            == providers.ProviderAnswer("合成回答")
        )
    assert len(calls) == 2 and all(client.is_closed for client in clients)
    assert KEY not in caplog.text and message not in caplog.text


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("status", [401, 429, 500, 503, 307])
@pytest.mark.parametrize("stage", ["models", "chat"])
def test_error_no_redirect_no_retry(monkeypatch, provider, status, stage, caplog):
    calls = []

    def handler(request):
        calls.append(request)
        if stage == "chat" and request.method == "GET":
            return response(provider, json=model_page(provider))
        return response(
            provider,
            status,
            headers={"location": "https://invalid.example.test/" + KEY},
            json={"error": {"message": KEY + "合成原文", "type": "synthetic", "code": status}},
        )

    clients = install_transport(monkeypatch, provider, handler)
    with caplog.at_level(logging.DEBUG), pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        asyncio.run(providers.call_provider(provider, "synthetic-model", "合成原文", SecretStr(KEY)))
    assert len(calls) == (2 if stage == "chat" else 1) and all(c.is_closed for c in clients)
    assert KEY not in caplog.text and "合成原文" not in caplog.text


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("kind", ["empty", "blank", "key", "partial", "tool", "json", "timeout"])
def test_bad_answers_are_sanitized(monkeypatch, provider, kind):
    calls = []

    def handler(request):
        calls.append(request)
        if request.method == "GET":
            return response(provider, json=model_page(provider))
        if kind == "timeout":
            raise (httpx.ReadTimeout if provider == "gemini" else httpx2.ReadTimeout)(KEY, request=request)
        if kind == "json":
            return response(provider, text="{")
        body = completion(
            provider,
            {"empty": "", "blank": "  ", "key": KEY}.get(kind, "合成回答"),
            ("MAX_TOKENS" if provider == "gemini" else "max_tokens") if kind == "partial" else None,
        )
        if kind == "tool":
            if provider == "gemini":
                body["candidates"][0]["content"]["parts"] = [
                    {"functionCall": {"name": "synthetic", "args": {}}}
                ]
            else:
                body["content"] = [{"type": "tool_use", "id": "tool_0", "name": "synthetic", "input": {}}]
        return response(provider, json=body)

    clients = install_transport(monkeypatch, provider, handler)
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        asyncio.run(providers.call_provider(provider, "synthetic-model", "一般合成問題", SecretStr(KEY)))
    assert all(c.is_closed for c in clients)
    assert len(calls) == 2 and calls[1].method == "POST"


@pytest.mark.parametrize("provider", PROVIDERS)
def test_all_pages_and_no_post_for_unlisted_model(monkeypatch, provider):
    calls = []

    def handler(request):
        calls.append(request)
        token = request.url.params.get("pageToken" if provider == "gemini" else "after_id")
        return response(
            provider,
            json=model_page(
                provider,
                ("synthetic-second",) if token else ("synthetic-model",),
                None if token else "synthetic-next",
            ),
        )

    install_transport(monkeypatch, provider, handler)
    assert asyncio.run(providers.list_provider_models(provider, SecretStr(KEY))) == [
        "synthetic-model",
        "synthetic-second",
    ]
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        asyncio.run(providers.call_provider(provider, KEY, "一般合成問題", SecretStr(KEY)))
    assert len(calls) == 4 and all(r.method == "GET" and not r.content for r in calls)


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("kind", ["key", "repeated_token", "too_many_pages", "oversized_page"])
def test_bad_model_pages_rejected(monkeypatch, provider, kind):
    calls = []

    def handler(request):
        calls.append(request)
        ids = (
            (KEY,)
            if kind == "key"
            else tuple(f"m-{i}" for i in range(101))
            if kind == "oversized_page"
            else ("m",)
        )
        token = (
            "same" if kind == "repeated_token" else f"next-{len(calls)}" if kind == "too_many_pages" else None
        )
        return response(provider, json=model_page(provider, ids, token))

    install_transport(monkeypatch, provider, handler)
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        asyncio.run(providers.list_provider_models(provider, SecretStr(KEY)))
    assert len(calls) <= 20


def test_gemini_filters_actions_and_thoughts(monkeypatch):
    def handler(request):
        if request.method == "GET":
            body = model_page("gemini")
            body["models"] += [
                {"name": "models/embed-only", "supportedGenerationMethods": ["embedContent"]},
                {"name": "models/../invalid", "supportedGenerationMethods": ["generateContent"]},
            ]
            return response("gemini", json=body)
        body = completion("gemini")
        body["candidates"][0]["content"]["parts"].insert(0, {"text": "合成內部思考", "thought": True})
        return response("gemini", json=body)

    install_transport(monkeypatch, "gemini", handler)
    assert asyncio.run(providers.list_provider_models("gemini", SecretStr(KEY))) == ["synthetic-model"]
    assert (
        asyncio.run(providers.call_provider("gemini", "synthetic-model", "一般合成問題", SecretStr(KEY)))
        == providers.ProviderAnswer("合成回答")
    )


def test_gemini_sdk_diagnostics_never_emit_untrusted_values(monkeypatch, caplog):
    calls = []
    stage = "models"

    def handler(request):
        calls.append(request)
        if request.method == "GET":
            if stage == "models":
                return response("gemini", json={"error": {"message": KEY + "synthetic-private-text"}})
            return response("gemini", json=model_page("gemini"))
        return response("gemini", json=completion("gemini", stop=KEY))

    install_transport(monkeypatch, "gemini", handler)
    with caplog.at_level(logging.DEBUG), warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
            asyncio.run(providers.list_provider_models("gemini", SecretStr(KEY)))
        stage = "chat"
        with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
            asyncio.run(
                providers.call_provider(
                    "gemini", "synthetic-model", "synthetic-private-text", SecretStr(KEY)
                )
            )
    assert [request.method for request in calls] == ["GET", "GET", "POST"]
    assert KEY not in caplog.text and "synthetic-private-text" not in caplog.text
    assert all(
        KEY not in str(item.message) and "synthetic-private-text" not in str(item.message)
        for item in caught
    )


def test_gemini_malformed_raw_model_page_fails_closed(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        body = model_page("gemini", token="synthetic-next") if len(calls) == 1 else {"unexpected": "invalid"}
        return response("gemini", json=body)

    install_transport(monkeypatch, "gemini", handler)
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        asyncio.run(providers.list_provider_models("gemini", SecretStr(KEY)))
    assert len(calls) == 2 and all(request.method == "GET" for request in calls)
    calls.clear()
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        asyncio.run(
            providers.call_provider("gemini", "synthetic-model", "synthetic-private-text", SecretStr(KEY))
        )
    assert len(calls) == 2 and all(request.method == "GET" for request in calls)


def test_concurrent_gemini_bad_response_never_warns_untrusted_values(monkeypatch):
    async def run():
        first_post = asyncio.Event()
        second_post = asyncio.Event()
        release_first = asyncio.Event()
        release_second = asyncio.Event()
        post_count = 0

        async def handler(request):
            nonlocal post_count
            if request.method == "GET":
                return response("gemini", json=model_page("gemini"))
            post_count += 1
            index = post_count
            (first_post if index == 1 else second_post).set()
            await (release_first if index == 1 else release_second).wait()
            reason = "STOP" if index == 1 else KEY + "synthetic-private-text"
            return response("gemini", json=completion("gemini", stop=reason))

        install_transport(monkeypatch, "gemini", handler)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            first = asyncio.create_task(
                providers.call_provider("gemini", "synthetic-model", "合成甲", SecretStr(KEY))
            )
            await first_post.wait()
            second = asyncio.create_task(
                providers.call_provider("gemini", "synthetic-model", "合成乙", SecretStr(KEY))
            )
            await second_post.wait()
            release_first.set()
            assert await first == providers.ProviderAnswer("合成回答")
            release_second.set()
            with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
                await second
            assert not caught

    asyncio.run(run())


@pytest.mark.parametrize("field", ["feedback_category", "candidate_severity", "usage_modality"])
def test_gemini_unknown_nested_enum_is_rejected_before_sdk_warning(monkeypatch, field):
    marker = KEY + "synthetic-private-text"

    def handler(request):
        if request.method == "GET":
            return response("gemini", json=model_page("gemini"))
        body = completion("gemini")
        if field == "feedback_category":
            body["promptFeedback"] = {"safetyRatings": [{"category": marker}]}
        elif field == "candidate_severity":
            body["candidates"][0]["safetyRatings"] = [{"severity": marker}]
        else:
            body["usageMetadata"] = {"promptTokensDetails": [{"modality": marker, "tokenCount": 1}]}
        return response("gemini", json=body)

    install_transport(monkeypatch, "gemini", handler)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
            asyncio.run(
                providers.call_provider("gemini", "synthetic-model", "synthetic-private-text", SecretStr(KEY))
            )
    assert not caught


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("operation", ["chat", "metadata"])
def test_entire_operation_deadline(monkeypatch, provider, operation):
    async def handler(request):
        await asyncio.sleep(0.1)
        return response(provider, json=model_page(provider))

    clients = install_transport(monkeypatch, provider, handler)
    monkeypatch.setattr(providers, "CHAT_TIMEOUT" if operation == "chat" else "METADATA_TIMEOUT", 0.005)
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        asyncio.run(
            providers.call_provider(provider, "synthetic-model", "合成問題", SecretStr(KEY))
            if operation == "chat"
            else providers.list_provider_models(provider, SecretStr(KEY))
        )
    assert all(c.is_closed for c in clients)


@pytest.mark.parametrize("provider", PROVIDERS)
def test_constructor_failure_closes_transports(monkeypatch, provider):
    clients = install_transport(monkeypatch, provider, lambda request: pytest.fail("不得發出請求"))

    def fail(**kwargs):
        raise RuntimeError(KEY)

    monkeypatch.setattr(
        providers if provider == "anthropic" else providers.genai,
        "AsyncAnthropic" if provider == "anthropic" else "Client",
        fail,
    )
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        asyncio.run(providers.list_provider_models(provider, SecretStr(KEY)))
    assert len(clients) == 1 and clients[0].is_closed


def test_gemini_transport_disables_proxy_and_redirects():
    async def run():
        async with providers._gemini_http_client() as client:
            assert client._trust_env is False and client.follow_redirects is False

    asyncio.run(run())


@pytest.mark.parametrize(
    "blocks",
    [
        [{"type": "thinking", "thinking": KEY + "合成思考標記", "signature": "0"}],
        [{"type": "thinking", "thinking": "", "signature": "0"}],
        [{"type": "redacted_thinking", "data": KEY + "合成隱藏標記"}],
    ],
)
def test_anthropic_content_ignores_thinking(monkeypatch, caplog, blocks):
    def handler(request):
        if request.method == "GET":
            return response("anthropic", json=model_page("anthropic"))
        body = completion("anthropic")
        body["content"] = [
            {"type": "text", "text": "合成"},
            *blocks,
            {"type": "text", "text": "回答"},
        ]
        return response("anthropic", json=body)

    clients = install_transport(monkeypatch, "anthropic", handler)
    with caplog.at_level(logging.DEBUG):
        answer = asyncio.run(
            providers.call_provider("anthropic", "synthetic-model", "合成一般問題", SecretStr(KEY))
        )
    assert answer == providers.ProviderAnswer("合成回答")
    assert KEY not in caplog.text and "合成思考標記" not in caplog.text
    assert "合成隱藏標記" not in caplog.text
    assert all(client.is_closed for client in clients)


@pytest.mark.parametrize(
    "blocks",
    [
        [{"type": "thinking", "thinking": "0"}],
        [{"type": "thinking", "signature": "0"}],
        [{"type": "thinking", "thinking": 1, "signature": "0"}],
        [{"type": "thinking", "thinking": "0", "signature": None}],
        [{"type": "redacted_thinking"}],
        [{"type": "redacted_thinking", "data": 1}],
        [{"type": "unknown", "text": "合成未知標記"}],
        [{"type": "tool_use", "id": "0", "name": "0", "input": {}}],
        [{"type": "text"}],
        [{"type": "text", "text": 1}],
        [{"type": "text", "text": KEY}],
    ],
)
def test_anthropic_content_rejects_invalid_blocks(monkeypatch, caplog, blocks):
    def handler(request):
        if request.method == "GET":
            return response("anthropic", json=model_page("anthropic"))
        body = completion("anthropic")
        body["content"] = [*blocks, {"type": "text", "text": "合成回答"}]
        return response("anthropic", json=body)

    clients = install_transport(monkeypatch, "anthropic", handler)
    with caplog.at_level(logging.DEBUG), pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        asyncio.run(providers.call_provider("anthropic", "synthetic-model", "合成一般問題", SecretStr(KEY)))
    assert KEY not in caplog.text and "合成未知標記" not in caplog.text
    assert all(client.is_closed for client in clients)


@pytest.mark.parametrize("stop", ["end_turn", "max_tokens"])
@pytest.mark.parametrize("text", [None, "   "])
def test_anthropic_content_rejects_thinking_without_text(monkeypatch, stop, text):
    def handler(request):
        if request.method == "GET":
            return response("anthropic", json=model_page("anthropic"))
        body = completion("anthropic", stop=stop)
        body["content"] = [{"type": "thinking", "thinking": "0", "signature": "0"}]
        if text is not None:
            body["content"].append({"type": "text", "text": text})
        return response("anthropic", json=body)

    install_transport(monkeypatch, "anthropic", handler)
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        asyncio.run(providers.call_provider("anthropic", "synthetic-model", "合成一般問題", SecretStr(KEY)))
