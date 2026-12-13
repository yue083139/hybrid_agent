"""streaming-replies design D4：轉接器串流（真 SDK、MockTransport 合成本體，格式同探針 P2）。

不連任何外部主機；金鑰為合成值。
"""

import asyncio
import json

import httpx
import httpx2
import pytest
from pydantic import SecretStr
from test_additional_cloud_provider import completion as additional_completion
from test_additional_cloud_provider import install_transport as install_additional
from test_additional_cloud_provider import model_page as additional_models
from test_openai_provider import completion as openai_completion
from test_openai_provider import install_transport as install_openai
from test_openai_provider import model_page as openai_models

from hybrid_gateway import providers
from hybrid_gateway.ollama_client import OVERFLOW_NOTICE, OllamaClient

KEY = SecretStr("sk-" + "0" * 32)


def sse(events):
    return "".join(
        (f"event: {name}\n" if name else "") + f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
        for name, data in events
    ).encode()


def openai_events(chunks, terminal="response.completed", final_text=None):
    final = openai_completion("".join(chunks) if final_text is None else final_text)
    events = [
        (
            "response.created",
            {
                "type": "response.created",
                "sequence_number": 0,
                "response": {**final, "status": "in_progress", "output": []},
            },
        )
    ]
    for index, chunk in enumerate(chunks, start=1):
        events.append(
            (
                "response.output_text.delta",
                {
                    "type": "response.output_text.delta",
                    "sequence_number": index,
                    "item_id": "msg_0",
                    "output_index": 0,
                    "content_index": 0,
                    "delta": chunk,
                    "logprobs": [],
                },
            )
        )
    if terminal == "response.completed":
        events.append((terminal, {"type": terminal, "sequence_number": 99, "response": final}))
    elif terminal == "response.incomplete":
        events.append(
            (
                terminal,
                {"type": terminal, "sequence_number": 99, "response": {**final, "status": "incomplete"}},
            )
        )
    elif terminal == "response.failed":
        events.append(
            (terminal, {"type": terminal, "sequence_number": 99, "response": {**final, "status": "failed"}})
        )
    return sse(events)


def collect():
    seen = []

    async def on_text(text):
        seen.append(text)

    return seen, on_text


def run_stream(provider, message="合成問題", **kwargs):
    seen, on_text = collect()

    async def go():
        return await providers.stream_provider(
            provider, "synthetic-model", message, KEY, on_text=on_text, **kwargs
        )

    return asyncio.run(go()), seen


# OpenAI


def openai_handler(body, posts):
    def handler(request):
        if request.url.path == "/v1/models":
            return httpx2.Response(200, json=openai_models())
        posts.append(json.loads(request.content))
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=body)

    return handler


def test_openai_stream_completed(monkeypatch):
    posts = []
    install_openai(monkeypatch, openai_handler(openai_events(["你好〔遮", "罩_1〕。"]), posts))
    answer, seen = run_stream("openai")
    assert seen == ["你好〔遮", "罩_1〕。"] and answer.text == "你好〔遮罩_1〕。"
    (body,) = posts
    assert body["stream"] is True and body["store"] is False and body["max_output_tokens"] == 4096


def test_openai_stream_wire_matches_non_stream(monkeypatch):
    posts = []

    def handler(request):
        if request.url.path == "/v1/models":
            return httpx2.Response(200, json=openai_models())
        body = json.loads(request.content)
        posts.append(body)
        if body.get("stream"):
            return httpx2.Response(
                200, headers={"content-type": "text/event-stream"}, content=openai_events(["合成"])
            )
        return httpx2.Response(200, json=openai_completion("合成"))

    install_openai(monkeypatch, handler)
    asyncio.run(providers.call_provider("openai", "synthetic-model", "合成問題", KEY, system="合成指示"))
    run_stream("openai", system="合成指示")
    plain, streamed = posts
    assert {k: v for k, v in streamed.items() if k != "stream"} == {
        k: v for k, v in plain.items() if k != "stream"
    }


@pytest.mark.parametrize(
    ("terminal", "final_text"),
    [
        ("response.incomplete", None),
        ("response.failed", None),
        (None, None),
        ("response.completed", "完成物件與逐段不同"),
        ("response.completed", "含金鑰 " + KEY.get_secret_value()),
    ],
)
def test_openai_stream_terminal_events(monkeypatch, terminal, final_text):
    install_openai(monkeypatch, openai_handler(openai_events(["合成", "回答"], terminal, final_text), []))
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        run_stream("openai")


def test_openai_tool_fallback_only_before_any_delta(monkeypatch):
    posts = []

    def handler(request):
        if request.url.path == "/v1/models":
            return httpx2.Response(200, json=openai_models())
        body = json.loads(request.content)
        posts.append(body)
        if "tools" in body:
            return httpx2.Response(400, json={"error": {"message": "合成工具錯誤"}})
        return httpx2.Response(
            200, headers={"content-type": "text/event-stream"}, content=openai_events(["降級", "回答"])
        )

    install_openai(monkeypatch, handler)
    answer, seen = run_stream("openai", web_search=True)
    assert ["tools" in body for body in posts] == [True, False]
    assert seen == ["降級", "回答"] and answer.text == "降級回答"


# Anthropic


def anthropic_events(chunks, stop="end_turn"):
    events = [
        (
            "message_start",
            {
                "type": "message_start",
                "message": {
                    "id": "msg_0",
                    "type": "message",
                    "role": "assistant",
                    "model": "synthetic-model",
                    "content": [],
                    "stop_reason": None,
                    "stop_sequence": None,
                    "usage": {"input_tokens": 1, "output_tokens": 0},
                },
            },
        ),
        (
            "content_block_start",
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        ),
    ]
    events += [
        (
            "content_block_delta",
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": c}},
        )
        for c in chunks
    ]
    events += [
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        (
            "message_delta",
            {
                "type": "message_delta",
                "delta": {"stop_reason": stop, "stop_sequence": None},
                "usage": {"output_tokens": 4},
            },
        ),
        ("message_stop", {"type": "message_stop"}),
    ]
    return sse(events)


def anthropic_handler(body, posts):
    def handler(request):
        if request.url.path == "/v1/models":
            return httpx2.Response(200, json=additional_models("anthropic"))
        posts.append(json.loads(request.content))
        return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=body)

    return handler


def test_anthropic_stream_chunks_without_search(monkeypatch):
    posts = []
    install_additional(
        monkeypatch, "anthropic", anthropic_handler(anthropic_events(["你好〔遮", "罩_1〕。"]), posts)
    )
    answer, seen = run_stream("anthropic", web_search=False)
    assert seen == ["你好〔遮", "罩_1〕。"] and answer.text == "你好〔遮罩_1〕。"
    assert posts[0]["stream"] is True and "tools" not in posts[0]


@pytest.mark.parametrize("stop", ["max_tokens", "refusal"])
def test_anthropic_stream_incomplete_is_error(monkeypatch, stop):
    install_additional(monkeypatch, "anthropic", anthropic_handler(anthropic_events(["合成"], stop), []))
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        run_stream("anthropic")


def test_anthropic_search_is_buffered(monkeypatch):
    posts = []

    def handler(request):
        if request.url.path == "/v1/models":
            return httpx2.Response(200, json=additional_models("anthropic"))
        posts.append(json.loads(request.content))
        return httpx2.Response(200, json=additional_completion("anthropic", "整段回答"))

    install_additional(monkeypatch, "anthropic", handler)
    answer, seen = run_stream("anthropic", web_search=True)
    assert seen == ["整段回答"] and answer.text == "整段回答"
    assert posts[0].get("stream") in (None, False) and "tools" in posts[0]


# Gemini


def test_gemini_is_buffered(monkeypatch):
    paths = []

    def handler(request):
        paths.append(request.url.path)
        if request.method == "GET":
            return httpx.Response(200, json=additional_models("gemini"))
        return httpx.Response(200, json=additional_completion("gemini", "整段回答"))

    install_additional(monkeypatch, "gemini", handler)
    answer, seen = run_stream("gemini")
    assert seen == ["整段回答"] and answer.text == "整段回答"
    assert not any("streamGenerateContent" in path for path in paths)
    assert any(path.endswith(":generateContent") for path in paths)


def test_gemini_buffered_validation_failure_emits_nothing(monkeypatch):
    seen_paths = []

    def handler(request):
        seen_paths.append(request.url.path)
        if request.method == "GET":
            return httpx.Response(200, json=additional_models("gemini"))
        return httpx.Response(200, json=additional_completion("gemini", "截斷", stop="MAX_TOKENS"))

    install_additional(monkeypatch, "gemini", handler)
    seen, on_text = collect()
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        asyncio.run(providers.stream_provider("gemini", "synthetic-model", "合成", KEY, on_text=on_text))
    assert seen == []


# Ollama


def ollama_transport(lines, requests):
    def handler(request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(
                200, json={"details": {"format": "gguf"}, "model_info": {"general.architecture": "qwen3"}}
            )
        requests.append(json.loads(request.content))
        return httpx.Response(
            200, content="".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines).encode()
        )

    return httpx.MockTransport(handler)


def local_lines(chunks, thinking=(), **final):
    lines = [
        {"message": {"role": "assistant", "content": "", "thinking": t}, "done": False} for t in thinking
    ]
    lines += [{"message": {"role": "assistant", "content": c}, "done": False} for c in chunks]
    lines.append({"message": {"role": "assistant", "content": ""}, "done": True, **final})
    return lines


def run_local(lines, **kwargs):
    requests = []
    client = OllamaClient("http://127.0.0.1:11434", "qwen3:4b", ollama_transport(lines, requests))
    seen, on_text = collect()
    answer = asyncio.run(client.answer_stream("合成問題", None, on_text=on_text, **kwargs))
    return answer, seen, requests


def test_ollama_stream_chunks_and_thinking():
    answer, seen, requests = run_local(
        local_lines(["本地", "回答"], thinking=["想", "法"], prompt_eval_count=10, eval_count=5)
    )
    assert seen == ["本地", "回答"]
    assert answer.text == "本地回答" and answer.thinking == "想法"
    chat = [r for r in requests if "messages" in r]
    assert chat[-1]["stream"] is True and "think" not in chat[-1]


def test_ollama_stream_overflow_notice():
    answer, seen, _ = run_local(local_lines(["很長的", "回答"], prompt_eval_count=4000, eval_count=200000))
    assert seen[-1] == "\n\n" + OVERFLOW_NOTICE
    assert answer.text == "很長的回答\n\n" + OVERFLOW_NOTICE == "".join(seen)


def test_ollama_stream_missing_done_is_error():
    from hybrid_gateway import ollama_client

    lines = local_lines(["半截"])[:-1]
    with pytest.raises(ollama_client.LocalStreamError):
        run_local(lines)
