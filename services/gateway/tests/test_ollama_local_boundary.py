"""Ollama 雲端代理與遠端別名不得收到任何聊天內容。"""

import asyncio
import json

import httpx
import pytest

from hybrid_gateway.ollama_client import ModelFailure, OllamaClient


@pytest.mark.parametrize(
    "fault",
    [
        "cloud",
        "status_string",
        "status_missing",
        "status_http",
        "remote",
        "alias",
        "show_http",
        "show_invalid",
    ],
)
def test_unverified_execution_never_posts_content(fault):
    chats = []

    def handler(request):
        if request.url.path == "/api/status":
            if fault == "status_http":
                return httpx.Response(503)
            if fault == "status_string":
                return httpx.Response(200, json={"cloud": {"disabled": "true"}})
            return httpx.Response(
                200, json={} if fault == "status_missing" else {"cloud": {"disabled": fault != "cloud"}}
            )
        if request.url.path == "/api/show":
            if fault == "show_http":
                return httpx.Response(404)
            data = {"details": {"format": "gguf"}, "model_info": {"general.architecture": "qwen3"}}
            if fault in {"remote", "alias"}:
                data["remote_host"] = "https://ollama.com"
                data["remote_model"] = "gpt-oss:120b"
            if fault == "show_invalid":
                data["model_info"] = {}
            return httpx.Response(200, json=data)
        chats.append(json.loads(request.content))
        return httpx.Response(200, json={"done": True, "message": {"content": "合成回答"}})

    async def run():
        client = OllamaClient("http://127.0.0.1:11434", "qwen3:14b", httpx.MockTransport(handler))
        try:
            with pytest.raises(ModelFailure):
                await client.answer("合成私密原文", "別名" if fault == "alias" else "gpt-oss:120b-cloud")
        finally:
            await client.client.aclose()

    asyncio.run(run())
    assert chats == []
