"""自訂指示走各家原生系統欄位（custom-instructions D6）；真 SDK、合成 HTTP 回應，禁止真雲端呼叫。

不附帶時的請求本體已由既有線路測試以完整相等斷言守住（test_openai_provider、test_additional_cloud_provider）。
"""

import asyncio
import json

import httpx
import pytest
import test_additional_cloud_provider as additional
import test_openai_provider as openai_wire
from pydantic import SecretStr

from hybrid_gateway import providers
from hybrid_gateway.ollama_client import OllamaClient

SYSTEM = "合成指示：回答一律使用繁體中文。"
MESSAGE = "合成一般問題乙"


def test_openai_instructions_field(monkeypatch):
    bodies = []

    def handler(request):
        if request.method == "GET":
            return openai_wire.httpx2.Response(200, json=openai_wire.model_page())
        bodies.append(json.loads(request.content))
        return openai_wire.httpx2.Response(200, json=openai_wire.completion())

    openai_wire.install_transport(monkeypatch, handler)
    key = SecretStr(openai_wire.KEY)
    asyncio.run(providers.call_provider("openai", "synthetic-model", MESSAGE, key, system=SYSTEM))
    assert bodies[0]["instructions"] == SYSTEM and bodies[0]["input"] == MESSAGE


@pytest.mark.parametrize("provider", additional.PROVIDERS)
def test_additional_system_fields(monkeypatch, provider):
    bodies = []

    def handler(request):
        if request.method == "GET":
            return additional.response(provider, json=additional.model_page(provider))
        bodies.append(json.loads(request.content))
        return additional.response(provider, json=additional.completion(provider))

    additional.install_transport(monkeypatch, provider, handler)
    key = SecretStr(additional.KEY)
    asyncio.run(providers.call_provider(provider, "synthetic-model", MESSAGE, key, system=SYSTEM))
    body = bodies[0]
    if provider == "gemini":
        assert body["systemInstruction"]["parts"] == [{"text": SYSTEM}]
        assert body["contents"] == [{"parts": [{"text": MESSAGE}], "role": "user"}]
    else:
        assert body["system"] == SYSTEM
        assert body["messages"] == [{"role": "user", "content": MESSAGE}]
    assert SYSTEM not in json.dumps(body.get("contents", body.get("messages")), ensure_ascii=False)


@pytest.mark.parametrize("system", [None, SYSTEM])
def test_ollama_answer_system_message(system):
    bodies = []

    def handler(request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={"details": {"format": "gguf"}, "model_info": {"a": "b"}})
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "合成回答"}, "done": True})

    client = OllamaClient("http://127.0.0.1:11435", "qwen3:4b", transport=httpx.MockTransport(handler))
    kwargs = {} if system is None else {"system": system}
    asyncio.run(client.answer(MESSAGE, **kwargs))
    expected = ([] if system is None else [{"role": "system", "content": SYSTEM}]) + [
        {"role": "user", "content": MESSAGE}
    ]
    assert bodies[0]["messages"] == expected
