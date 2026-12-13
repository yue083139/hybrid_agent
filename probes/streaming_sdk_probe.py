"""串流回覆提案前探針：三家 SDK 的串流介面如何解析依官方文件格式構造的合成 SSE。

不連任何外部主機：以 MockTransport 回放合成本體，只記錄 SDK（倉外）在本倉鎖定版本下的行為——
請求打到哪個路徑、本體帶什麼串流旗標、逐段事件型別、結束時能否取得完整回應與結束原因。
真供應商的串流格式不在此證實（無金鑰、無外網），屬負責人真棧探針（design「未決」）。
用法：cd services/gateway && uv run python ../../probes/streaming_sdk_probe.py
"""

import asyncio
import importlib.metadata as metadata
import json

import httpx
import httpx2
from anthropic import AsyncAnthropic
from google import genai
from google.genai import types
from openai import AsyncOpenAI

FAKE_KEY = "sk-" + "0" * 40


def sse(events):
    return "".join(
        (f"event: {name}\n" if name else "") + f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
        for name, data in events
    ).encode()


seen: dict[str, list] = {}


def recorder(label, body, module):
    def handler(request):
        payload = json.loads(request.content or b"{}")
        seen.setdefault(label, []).append(
            {"method": request.method, "path": request.url.path, "query": request.url.query.decode() if isinstance(request.url.query, bytes) else str(request.url.query), "stream": payload.get("stream")}
        )
        return module.Response(200, headers={"content-type": "text/event-stream"}, content=body)

    return handler


OPENAI_RESPONSE = {
    "id": "resp_0", "object": "response", "created_at": 0, "status": "completed", "model": "gpt-synthetic",
    "output": [{"type": "message", "id": "msg_0", "status": "completed", "role": "assistant",
                "content": [{"type": "output_text", "text": "你好〔遮罩_1〕。", "annotations": []}]}],
    "parallel_tool_calls": False, "tool_choice": "auto", "tools": [],
}
OPENAI_EVENTS = [
    ("response.created", {"type": "response.created", "sequence_number": 0, "response": {**OPENAI_RESPONSE, "status": "in_progress", "output": []}}),
    ("response.output_text.delta", {"type": "response.output_text.delta", "sequence_number": 1, "item_id": "msg_0", "output_index": 0, "content_index": 0, "delta": "你好〔遮", "logprobs": []}),
    ("response.output_text.delta", {"type": "response.output_text.delta", "sequence_number": 2, "item_id": "msg_0", "output_index": 0, "content_index": 0, "delta": "罩_1〕。", "logprobs": []}),
    ("response.completed", {"type": "response.completed", "sequence_number": 3, "response": OPENAI_RESPONSE}),
]

ANTHROPIC_EVENTS = [
    ("message_start", {"type": "message_start", "message": {"id": "msg_0", "type": "message", "role": "assistant", "model": "claude-synthetic", "content": [], "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 0}}}),
    ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
    ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "你好〔遮"}}),
    ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "罩_1〕。"}}),
    ("content_block_stop", {"type": "content_block_stop", "index": 0}),
    ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 4}}),
    ("message_stop", {"type": "message_stop"}),
]

GEMINI_EVENTS = [
    (None, {"candidates": [{"content": {"role": "model", "parts": [{"text": "你好〔遮"}]}, "index": 0}]}),
    (None, {"candidates": [{"content": {"role": "model", "parts": [{"text": "罩_1〕。"}]}, "finishReason": "STOP", "index": 0}]}),
]


async def probe_openai():
    client = AsyncOpenAI(api_key=FAKE_KEY, base_url="https://api.openai.com/v1", max_retries=0,
                         http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(recorder("openai", sse(OPENAI_EVENTS), httpx2))))
    async with client:
        stream = await client.responses.create(model="gpt-synthetic", input="合成", store=False, stream=True, max_output_tokens=16)
        kinds, deltas, final = [], [], None
        async for event in stream:
            kinds.append(event.type)
            if event.type == "response.output_text.delta":
                deltas.append(event.delta)
            if event.type == "response.completed":
                final = event.response
    print("[探針] openai 請求:", seen["openai"])
    print("[探針] openai 事件:", kinds)
    print("[探針] openai 片段:", deltas, "完成物件 status=", final.status, "output_text=", final.output_text)


async def probe_anthropic():
    client = AsyncAnthropic(api_key=FAKE_KEY, base_url="https://api.anthropic.com", max_retries=0,
                            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(recorder("anthropic", sse(ANTHROPIC_EVENTS), httpx2))))
    async with client:
        async with client.messages.stream(model="claude-synthetic", max_tokens=16, messages=[{"role": "user", "content": "合成"}]) as stream:
            deltas = [text async for text in stream.text_stream]
            final = await stream.get_final_message()
    print("[探針] anthropic 請求:", seen["anthropic"])
    print("[探針] anthropic 片段:", deltas, "完成物件 stop_reason=", final.stop_reason, "區塊=", [block.type for block in final.content])


async def probe_gemini():
    transport = httpx.AsyncClient(transport=httpx.MockTransport(recorder("gemini", sse(GEMINI_EVENTS), httpx)))
    sdk = genai.Client(api_key=FAKE_KEY, vertexai=False, http_options=types.HttpOptions(
        base_url="https://generativelanguage.googleapis.com", api_version="v1beta", timeout=60000,
        retry_options=types.HttpRetryOptions(attempts=1), httpx_async_client=transport))
    chunks = []
    async for chunk in await sdk.aio.models.generate_content_stream(model="gemini-synthetic", contents="合成"):
        candidate = chunk.candidates[0]
        chunks.append(("".join(part.text or "" for part in candidate.content.parts), str(candidate.finish_reason)))
    await sdk.aio.aclose()
    print("[探針] gemini 請求:", seen["gemini"])
    print("[探針] gemini 片段與結束原因:", chunks)


async def main():
    print("[探針] 版本:", {k: metadata.version(k) for k in ("openai", "anthropic", "google-genai", "httpx", "httpx2")})
    for probe in (probe_openai, probe_anthropic, probe_gemini):
        try:
            await probe()
        except Exception as exc:  # 探針要記下 SDK 拒收的型別，不吞掉
            print(f"[探針] {probe.__name__} 例外：{type(exc).__name__}: {str(exc)[:200]}")


asyncio.run(main())
