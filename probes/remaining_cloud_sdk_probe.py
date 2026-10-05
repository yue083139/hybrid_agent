"""以全零假金鑰與合成 HTTP 回應核對兩家官方 SDK，不發真對話。"""

import asyncio
import json
import sys
from importlib.metadata import version
from pathlib import Path

import httpx
import httpx2
from anthropic import AsyncAnthropic
from google import genai
from google.genai import types


async def probe():
    wires = []
    key = "0" * 32

    def handler(request):
        payload = json.loads(request.content) if request.content else {}
        wires.append({"method": request.method, "url": str(request.url),
                      "body_keys": sorted(payload), "key_in_url": key in str(request.url)})
        assert key not in str(request.url)
        if request.url.host == "api.anthropic.com":
            assert request.headers["x-api-key"] == key
            if request.url.path == "/v1/models":
                return httpx2.Response(200, json={"data": [{"id": "synthetic-model", "display_name": "合成模型", "type": "model", "created_at": "2026-01-01T00:00:00Z"}], "has_more": False, "first_id": "synthetic-model", "last_id": "synthetic-model"})
            assert payload["messages"] == [{"role": "user", "content": "合成一般問題"}]
            assert payload["stream"] is False
            return httpx2.Response(200, json={"id": "msg_0", "type": "message", "role": "assistant", "model": "synthetic-model", "content": [{"type": "text", "text": "合成回答"}], "stop_reason": "end_turn", "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}})
        assert request.url.host == "generativelanguage.googleapis.com"
        assert request.headers["x-goog-api-key"] == key
        if request.url.path == "/v1beta/models":
            return httpx.Response(200, json={"models": [{"name": "models/synthetic-model", "supportedGenerationMethods": ["generateContent"]}]})
        assert request.url.path == "/v1beta/models/synthetic-model:generateContent"
        assert payload["contents"] == [{"parts": [{"text": "合成一般問題"}], "role": "user"}]
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "合成回答"}], "role": "model"}, "finishReason": "STOP"}]})

    async with AsyncAnthropic(api_key=key, base_url="https://api.anthropic.com", max_retries=0,
                             http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler), trust_env=False, follow_redirects=False)) as client:
        page = await client.models.list()
        response = await client.messages.create(model="synthetic-model", max_tokens=4096, stream=False, messages=[{"role": "user", "content": "合成一般問題"}])
        anthropic_result = {"models_parsed": len(page.data), "text_parsed": response.content[0].text == "合成回答", "stop_reason": response.stop_reason}
    transport_client = httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False, follow_redirects=False)
    client = genai.Client(api_key=key, vertexai=False, http_options=types.HttpOptions(
        base_url="https://generativelanguage.googleapis.com", api_version="v1beta",
        timeout=60000, retry_options=types.HttpRetryOptions(attempts=1), httpx_async_client=transport_client))
    try:
        page = await client.aio.models.list()
        response = await client.aio.models.generate_content(model="synthetic-model", contents="合成一般問題", config=types.GenerateContentConfig(max_output_tokens=4096, automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)))
        google_result = {"models_parsed": len(page.page), "name": page.page[0].name, "actions": page.page[0].supported_actions, "text_parsed": response.text == "合成回答", "finish_reason": response.candidates[0].finish_reason.value}
    finally:
        await client.aio.aclose()
        client.close()
        await transport_client.aclose()
    return {"versions": {p: version(p) for p in ("google-genai", "anthropic", "httpx", "httpx2")}, "anthropic": anthropic_result, "gemini": google_result, "wires": wires, "success_source": "synthetic_transport", "live_models_and_answer": "未跑：真金鑰由使用者在本機網頁提供"}


if __name__ == "__main__":
    result = asyncio.run(probe())
    output = json.dumps(result, ensure_ascii=False, indent=2)
    Path(sys.argv[1]).write_text(output + "\n", encoding="utf-8")
    print(output)
