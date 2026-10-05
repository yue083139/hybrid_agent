"""以全零假金鑰與合成 HTTP 回應核對三家官方 SDK 的連網搜尋請求形狀與回應解析，不發真對話。"""

import asyncio
import json
import sys
from importlib.metadata import version
from pathlib import Path

import httpx
import httpx2
from anthropic import AsyncAnthropic, BadRequestError as AnthropicBadRequest
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from openai import AsyncOpenAI, BadRequestError as OpenAIBadRequest

KEY = "0" * 32
QUESTION = "合成一般問題"
SRC = "https://example.com/synthetic"


def openai_body():
    return {
        "id": "resp_0", "object": "response", "created_at": 0, "status": "completed", "model": "synthetic-model",
        "parallel_tool_calls": True, "tool_choice": "auto", "tools": [], "error": None, "incomplete_details": None,
        "output": [
            {"type": "web_search_call", "id": "ws_0", "status": "completed",
             "action": {"type": "search", "query": "合成查詢"}},
            {"type": "message", "id": "msg_0", "status": "completed", "role": "assistant", "content": [
                {"type": "output_text", "text": "合成回答", "annotations": [
                    {"type": "url_citation", "start_index": 0, "end_index": 4, "url": SRC, "title": "合成來源"}]}]},
        ],
    }


def anthropic_body():
    return {
        "id": "msg_0", "type": "message", "role": "assistant", "model": "synthetic-model",
        "content": [
            {"type": "server_tool_use", "id": "srvtoolu_0", "name": "web_search", "input": {"query": "合成查詢"}},
            {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_0", "content": [
                {"type": "web_search_result", "url": SRC, "title": "合成來源", "encrypted_content": "0", "page_age": None}]},
            {"type": "text", "text": "合成回答", "citations": [
                {"type": "web_search_result_location", "url": SRC, "title": "合成來源", "encrypted_index": "0",
                 "cited_text": "合成"}]},
        ],
        "stop_reason": "end_turn", "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1, "server_tool_use": {"web_search_requests": 1}},
    }


def gemini_body():
    return {"candidates": [{
        "content": {"parts": [{"text": "合成回答"}], "role": "model"}, "finishReason": "STOP",
        "groundingMetadata": {
            "webSearchQueries": ["合成查詢"],
            "groundingChunks": [{"web": {"uri": SRC, "title": "合成來源"}}],
            "groundingSupports": [{"segment": {"startIndex": 0, "endIndex": 4, "text": "合成回答"},
                                   "groundingChunkIndices": [0]}],
            "searchEntryPoint": {"renderedContent": "<div>合成建議</div>"},
        }}]}


async def probe():
    wires = []
    reject_tools = {"value": False}

    def handler(request):
        payload = json.loads(request.content) if request.content else {}
        wires.append({"host": request.url.host, "method": request.method, "path": request.url.path,
                      "tools": payload.get("tools"), "key_in_url": KEY in str(request.url)})
        assert KEY not in str(request.url)
        has_tools = bool(payload.get("tools"))
        host = request.url.host
        module = httpx if host == "generativelanguage.googleapis.com" else httpx2
        if reject_tools["value"] and has_tools:
            return module.Response(400, json={"error": {"type": "invalid_request_error", "message": "合成：不支援工具",
                                                        "code": 400, "status": "INVALID_ARGUMENT"}})
        if host == "api.openai.com":
            return httpx2.Response(200, json=openai_body())
        if host == "api.anthropic.com":
            return httpx2.Response(200, json=anthropic_body())
        return httpx.Response(200, json=gemini_body())

    result = {}

    async with AsyncOpenAI(api_key=KEY, base_url="https://api.openai.com/v1", max_retries=0, http_client=httpx2.AsyncClient(
            transport=httpx2.MockTransport(handler), trust_env=False, follow_redirects=False)) as client:
        r = await client.responses.create(model="synthetic-model", input=QUESTION, store=False, stream=False,
                                          max_output_tokens=4096, tools=[{"type": "web_search"}])
        message = [item for item in r.output if item.type == "message"][0]
        result["openai"] = {
            "output_types": [item.type for item in r.output],
            "output_text": r.output_text,
            "annotations": [a.model_dump() for a in message.content[0].annotations],
        }
        reject_tools["value"] = True
        try:
            await client.responses.create(model="synthetic-model", input=QUESTION, store=False, stream=False,
                                          max_output_tokens=4096, tools=[{"type": "web_search"}])
        except OpenAIBadRequest as e:
            result["openai"]["tool_400"] = {"exception": type(e).__name__, "status": e.status_code}
        reject_tools["value"] = False

    async with AsyncAnthropic(api_key=KEY, base_url="https://api.anthropic.com", max_retries=0, http_client=httpx2.AsyncClient(
            transport=httpx2.MockTransport(handler), trust_env=False, follow_redirects=False)) as client:
        r = await client.messages.create(model="synthetic-model", max_tokens=4096, stream=False,
                                         messages=[{"role": "user", "content": QUESTION}],
                                         tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}])
        result["anthropic"] = {
            "block_types": [b.type for b in r.content],
            "classes": [type(b).__name__ for b in r.content],
            "citations": [c.model_dump() for b in r.content if b.type == "text" for c in (b.citations or [])],
            "result_urls": [x.url for b in r.content if b.type == "web_search_tool_result" for x in b.content],
            "stop_reason": r.stop_reason,
        }
        reject_tools["value"] = True
        try:
            await client.messages.create(model="synthetic-model", max_tokens=4096, stream=False,
                                         messages=[{"role": "user", "content": QUESTION}],
                                         tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}])
        except AnthropicBadRequest as e:
            result["anthropic"]["tool_400"] = {"exception": type(e).__name__, "status": e.status_code}
        reject_tools["value"] = False

    transport = httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False, follow_redirects=False)
    client = genai.Client(api_key=KEY, vertexai=False, http_options=types.HttpOptions(
        base_url="https://generativelanguage.googleapis.com", api_version="v1beta", timeout=60000,
        retry_options=types.HttpRetryOptions(attempts=1), httpx_async_client=transport))
    config = types.GenerateContentConfig(
        max_output_tokens=4096, tools=[types.Tool(google_search=types.GoogleSearch())],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
    try:
        r = await client.aio.models.generate_content(model="synthetic-model", contents=QUESTION, config=config)
        g = r.candidates[0].grounding_metadata
        result["gemini"] = {
            "part_keys": [sorted(p.model_dump(exclude_none=True)) for p in r.candidates[0].content.parts],
            "chunks": [{"uri": c.web.uri, "title": c.web.title} for c in g.grounding_chunks],
            "has_search_entry_point": g.search_entry_point is not None,
            "finish_reason": r.candidates[0].finish_reason.value,
        }
        reject_tools["value"] = True
        try:
            await client.aio.models.generate_content(model="synthetic-model", contents=QUESTION, config=config)
        except genai_errors.ClientError as e:
            result["gemini"]["tool_400"] = {"exception": type(e).__name__, "status": e.code}
    finally:
        await client.aio.aclose()
        client.close()
        await transport.aclose()

    return {
        "versions": {p: version(p) for p in ("openai", "anthropic", "google-genai", "httpx", "httpx2")},
        **result,
        "wires": wires,
        "success_source": "synthetic_transport",
        "live_search_and_date_answer": "未跑：真金鑰由使用者在本機網頁提供",
    }


if __name__ == "__main__":
    output = json.dumps(asyncio.run(probe()), ensure_ascii=False, indent=2)
    Path(sys.argv[1]).write_text(output + "\n", encoding="utf-8")
    print(output)
