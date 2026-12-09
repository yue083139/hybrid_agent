"""cloud-web-search 驗收：三家搜尋工具、最終文字與來源、400 單次降級；全為合成線路，禁止真雲端呼叫。"""

import asyncio
import json
from pathlib import Path

import httpx
import httpx2
import pytest
import yaml
from controls_helpers import ALLOW
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from pydantic import SecretStr
from test_additional_cloud_provider import install_transport
from test_merge_routing import FakeLocal
from test_openai_endpoints import local_handler

from hybrid_gateway import egress, providers
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.models import Target
from hybrid_gateway.risk import classify
from hybrid_gateway.vault import Vault

KEY = "0" * 32
PROVIDERS = ["openai", "gemini", "anthropic"]
SRC_A = "https://example.com/a"
SRC_B = "https://example.org/b"
TOOLS = {
    "openai": [{"type": "web_search"}],
    "anthropic": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}],
    "gemini": [{"googleSearch": {}}],
}


CONTRACT = yaml.safe_load(
    (Path(__file__).resolve().parents[3] / "contracts/openapi.yaml").read_text(encoding="utf-8")
)


def contract_validator(name):
    return Draft202012Validator(
        {"$ref": f"#/components/schemas/{name}", "components": CONTRACT["components"]}
    )


def page(provider):
    if provider == "openai":
        return {
            "object": "list",
            "data": [{"id": "synthetic-model", "object": "model", "created": 0, "owned_by": "s"}],
        }
    if provider == "gemini":
        return {
            "models": [{"name": "models/synthetic-model", "supportedGenerationMethods": ["generateContent"]}]
        }
    return {
        "data": [
            {
                "id": "synthetic-model",
                "display_name": "合成",
                "type": "model",
                "created_at": "2026-01-01T00:00:00Z",
            }
        ],
        "has_more": False,
        "first_id": "synthetic-model",
        "last_id": "synthetic-model",
    }


def body(provider, text="合成回答", sources=(), extra_output=(), blocks=None, stop=None, search=True):
    """sources 為 (url, title) 序列，依各家原生格式放入引用欄位；search=False 為未帶工具時的回應。"""
    if not search and provider == "anthropic" and blocks is None:
        blocks = [{"type": "text", "text": text}]
    if provider == "openai":
        annotations = [
            {"type": "url_citation", "start_index": 0, "end_index": 1, "url": u, "title": t}
            for u, t in sources
        ]
        return {
            "id": "resp_0",
            "object": "response",
            "created_at": 0,
            "status": "completed",
            "model": "synthetic-model",
            "output": [
                *extra_output,
                *(
                    [
                        {
                            "type": "web_search_call",
                            "id": "ws_0",
                            "status": "completed",
                            "action": {"type": "search", "query": "合成查詢"},
                        }
                    ]
                    if search
                    else []
                ),
                {
                    "id": "msg_0",
                    "type": "message",
                    "role": "assistant",
                    "status": "completed",
                    "content": [{"type": "output_text", "text": text, "annotations": annotations}],
                },
            ],
        }
    if provider == "gemini":
        meta = {
            "webSearchQueries": ["合成查詢"],
            "groundingChunks": [{"web": {"uri": u, "title": t}} for u, t in sources],
            "searchEntryPoint": {"renderedContent": "<div>合成建議</div>"},
        }
        return {
            "candidates": [
                {
                    "content": {"parts": [{"text": text}], "role": "model"},
                    "finishReason": stop or "STOP",
                    **({"groundingMetadata": meta} if search else {}),
                }
            ]
        }
    citations = [
        {
            "type": "web_search_result_location",
            "url": u,
            "title": t,
            "encrypted_index": "0",
            "cited_text": "合成",
        }
        for u, t in sources
    ]
    content = (
        blocks
        if blocks is not None
        else [
            {"type": "text", "text": "我將搜尋。"},
            {
                "type": "server_tool_use",
                "id": "srvtoolu_0",
                "name": "web_search",
                "input": {"query": "合成查詢"},
            },
            {
                "type": "web_search_tool_result",
                "tool_use_id": "srvtoolu_0",
                "content": [
                    {
                        "type": "web_search_result",
                        "url": SRC_A,
                        "title": "甲",
                        "encrypted_content": "0",
                        "page_age": None,
                    }
                ],
            },
            {"type": "text", "text": text, "citations": citations},
        ]
    )
    return {
        "id": "msg_0",
        "type": "message",
        "role": "assistant",
        "model": "synthetic-model",
        "content": content,
        "stop_reason": stop or "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }


def reply(provider, status=200, **kwargs):
    return (httpx.Response if provider == "gemini" else httpx2.Response)(status, **kwargs)


def error_body(status):
    return {
        "error": {
            "type": "invalid_request_error",
            "message": "合成錯誤",
            "code": status,
            "status": "INVALID_ARGUMENT",
        }
    }


def wire(monkeypatch, provider, posts):
    """posts：依序回應各次生成 POST 的 (status, json)；回傳收到的 POST 本體清單。"""
    sent = []
    queue = list(posts)

    def handler(request):
        if request.method == "GET":
            assert not request.content
            return reply(provider, json=page(provider))
        sent.append(json.loads(request.content))
        status, payload = queue.pop(0)
        return reply(provider, status, json=payload)

    install_transport(monkeypatch, "gemini" if provider == "gemini" else "anthropic", handler)
    return sent


def call(provider, web_search=True):
    return asyncio.run(
        providers.call_provider(
            provider, "synthetic-model", "合成一般問題", SecretStr(KEY), web_search=web_search
        )
    )


def tools_of(provider, payload):
    return payload.get("tools")


@pytest.mark.parametrize("provider", PROVIDERS)
def test_generation_carries_official_search_tool_and_sources(monkeypatch, provider):
    sent = wire(monkeypatch, provider, [(200, body(provider, sources=[(SRC_A, "甲來源")]))])
    answer = call(provider)
    assert isinstance(answer, providers.ProviderAnswer)
    assert answer.text == "合成回答"
    assert answer.sources == [{"url": SRC_A, "title": "甲來源"}]
    assert len(sent) == 1 and tools_of(provider, sent[0]) == TOOLS[provider]


def test_openai_requires_search_and_requests_citable_web_sources(monkeypatch):
    sent = wire(monkeypatch, "openai", [(200, body("openai", sources=[(SRC_A, "甲")]))])
    call("openai")
    assert sent[0]["tool_choice"] == "required"
    assert sent[0]["include"] == ["web_search_call.action.sources"]
    assert sent[0]["input"] == "合成一般問題\n請搜尋網頁確認答案，附上至少一個實際 https 網頁來源。"


def test_openai_returns_retrieved_urls_when_answer_has_no_citations(monkeypatch):
    payload = body("openai")
    payload["output"][0]["action"]["sources"] = [
        {"type": "url", "url": SRC_A},
        {"type": "url", "url": SRC_A},
        {"type": "url", "url": "javascript:alert(1)"},
        {"type": "api", "name": "合成時間資料", "url": None},
        {"type": "url", "url": SRC_B},
    ]
    wire(monkeypatch, "openai", [(200, payload)])
    assert call("openai").sources == [
        {"url": SRC_A, "title": "example.com"},
        {"url": SRC_B, "title": "example.org"},
    ]


def test_openai_keeps_citation_titles_before_retrieved_urls(monkeypatch):
    payload = body("openai", sources=[(SRC_A, "引用標題")])
    payload["output"][0]["action"]["sources"] = [
        {"type": "url", "url": SRC_A},
        {"type": "url", "url": SRC_B},
    ]
    wire(monkeypatch, "openai", [(200, payload)])
    assert call("openai").sources == [
        {"url": SRC_A, "title": "引用標題"},
        {"url": SRC_B, "title": "example.org"},
    ]


def test_openai_retrieved_url_echoing_key_fails_whole_answer(monkeypatch):
    payload = body("openai")
    payload["output"][0]["action"]["sources"] = [{"type": "url", "url": SRC_A + KEY}]
    wire(monkeypatch, "openai", [(200, payload)])
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        call("openai")


@pytest.mark.parametrize("provider", PROVIDERS)
def test_without_flag_no_tools_and_no_sources(monkeypatch, provider):
    sent = wire(monkeypatch, provider, [(200, body(provider, search=False))])
    answer = call(provider, web_search=False)
    assert answer.text == "合成回答" and answer.sources == []
    assert "tools" not in sent[0]
    assert all(name not in sent[0] for name in ("instructions", "include", "tool_choice"))


@pytest.mark.parametrize("provider", PROVIDERS)
def test_metadata_listing_never_sends_tools(monkeypatch, provider):
    seen = []

    def handler(request):
        seen.append((request.method, request.content))
        return reply(provider, json=page(provider))

    install_transport(monkeypatch, "gemini" if provider == "gemini" else "anthropic", handler)
    assert asyncio.run(providers.list_provider_models(provider, SecretStr(KEY))) == ["synthetic-model"]
    assert seen and all(method == "GET" and not content for method, content in seen)


def test_claude_final_text_after_last_search_and_citations_from_all_blocks(monkeypatch):
    def cite(*urls):
        return [
            {
                "type": "web_search_result_location",
                "url": u,
                "title": "標題" + u[-1],
                "encrypted_index": "0",
                "cited_text": "合成",
            }
            for u in urls
        ]

    search = [
        {"type": "server_tool_use", "id": "srvtoolu_1", "name": "web_search", "input": {"query": "合成查詢"}},
        {
            "type": "web_search_tool_result",
            "tool_use_id": "srvtoolu_1",
            "content": {"type": "web_search_tool_result_error", "error_code": "max_uses_exceeded"},
        },
    ]
    blocks = [
        {"type": "text", "text": "前置過場句。", "citations": cite("https://example.net/z")},
        {"type": "server_tool_use", "id": "srvtoolu_0", "name": "web_search", "input": {"query": "合成查詢"}},
        {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_0", "content": []},
        {"type": "text", "text": "中段。"},
        *search,
        {"type": "text", "text": "第一段，", "citations": cite(SRC_A)},
        {"type": "text", "text": "第二段，"},
        {"type": "text", "text": "第三段。", "citations": cite(SRC_B, SRC_A)},
    ]
    wire(monkeypatch, "anthropic", [(200, body("anthropic", blocks=blocks))])
    answer = call("anthropic")
    assert answer.text == "第一段，第二段，第三段。"
    assert answer.sources == [{"url": SRC_A, "title": "標題a"}, {"url": SRC_B, "title": "標題b"}]


@pytest.mark.parametrize(
    "blocks,stop",
    [
        (
            [
                {"type": "server_tool_use", "id": "s", "name": "web_fetch", "input": {}},
                {"type": "text", "text": "回答"},
            ],
            None,
        ),
        (
            [
                {"type": "tool_use", "id": "t", "name": "web_search", "input": {}},
                {"type": "text", "text": "回答"},
            ],
            None,
        ),
        ([{"type": "text", "text": "回答"}], "pause_turn"),
        (
            [
                {"type": "server_tool_use", "id": "s", "name": "web_search", "input": {}},
                {"type": "web_search_tool_result", "tool_use_id": "s", "content": []},
            ],
            None,
        ),
    ],
    ids=["other-server-tool", "client-tool", "pause-turn", "no-final-text"],
)
def test_claude_rejects_non_search_tools_pause_and_empty(monkeypatch, blocks, stop):
    sent = wire(monkeypatch, "anthropic", [(200, body("anthropic", blocks=blocks, stop=stop))])
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        call("anthropic")
    assert len(sent) == 1


def test_claude_search_blocks_rejected_when_search_not_requested(monkeypatch):
    wire(monkeypatch, "anthropic", [(200, body("anthropic", sources=[(SRC_A, "甲")]))])
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        call("anthropic", web_search=False)


def test_openai_rejects_non_search_output_items(monkeypatch):
    extra = [
        {
            "type": "function_call",
            "id": "fc_0",
            "call_id": "c",
            "name": "f",
            "arguments": "{}",
            "status": "completed",
        }
    ]
    wire(monkeypatch, "openai", [(200, body("openai", extra_output=extra))])
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        call("openai")


@pytest.mark.parametrize("provider", PROVIDERS)
def test_source_filtering_dedupe_title_and_cap(monkeypatch, provider):
    bad = [
        "javascript:alert(1)",
        "http://example.com/x",
        "https:///x",
        "https://?q",
        "https://:443/x",
        "https://u@example.com/x",
        "https://example.com/" + "a" * 2048,
        "https://example.com/a\nb",
        "https://example.com/a b",
        "https://example.com/\x00",
        "",
    ]
    good = [f"https://example.com/{i}" for i in range(25)]
    raw = [(u, "壞") for u in bad] + [(good[0], "  "), (good[0], "重複"), (good[1], "長" * 400)]
    raw += [(u, f"來源{i}") for i, u in enumerate(good[2:], 2)]
    wire(monkeypatch, provider, [(200, body(provider, sources=raw))])
    sources = call(provider).sources
    assert [s["url"] for s in sources] == good[:20]
    assert sources[0]["title"] == "example.com"
    assert sources[1]["title"] == "長" * 300
    assert all(1 <= len(s["title"]) <= 300 for s in sources)


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("where", ["url", "title"])
def test_source_echoing_key_fails_whole_answer(monkeypatch, provider, where):
    pair = ("https://example.com/" + KEY, "標題") if where == "url" else (SRC_A, "標題" + KEY)
    wire(monkeypatch, provider, [(200, body(provider, sources=[pair]))])
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        call(provider)


def test_sources_drop_urls_urlsplit_rejects_and_catch_split_key():
    key = SecretStr(KEY)
    pairs = [("https://[x/a", "壞"), ("https://ex" + chr(0xFF0F) + "ample.com/a", "壞"), (SRC_A, "好")]
    assert providers._sources(pairs, key) == [{"url": SRC_A, "title": "好"}]
    with pytest.raises(ValueError):
        providers._sources([(SRC_A, KEY[:10] + chr(0x200B) + KEY[10:])], key)


@pytest.mark.parametrize("provider", PROVIDERS)
def test_tool_400_retries_once_without_tools(monkeypatch, provider):
    sent = wire(monkeypatch, provider, [(400, error_body(400)), (200, body(provider, search=False))])
    answer = call(provider)
    assert answer.text == "合成回答" and answer.sources == []
    assert len(sent) == 2
    assert tools_of(provider, sent[0]) == TOOLS[provider] and "tools" not in sent[1]
    first, second = (dict(p) for p in sent)
    first.pop("tools")
    if provider == "openai":
        for name in ("instructions", "include", "tool_choice"):
            first.pop(name, None)
            assert name not in second
        assert second["input"] == "合成一般問題"
        assert first["input"] == second["input"] + "\n請搜尋網頁確認答案，附上至少一個實際 https 網頁來源。"
        first["input"] = second["input"]
    assert first == second


@pytest.mark.parametrize("provider", PROVIDERS)
def test_second_400_fails_without_third_post(monkeypatch, provider):
    sent = wire(monkeypatch, provider, [(400, error_body(400)), (400, error_body(400))])
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        call(provider)
    assert len(sent) == 2


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("status", [401, 403, 429, 500, 503])
def test_other_errors_never_resend(monkeypatch, provider, status):
    sent = wire(monkeypatch, provider, [(status, error_body(status))])
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        call(provider)
    assert len(sent) == 1


@pytest.mark.parametrize("provider", PROVIDERS)
def test_400_without_search_flag_never_resends(monkeypatch, provider):
    sent = wire(monkeypatch, provider, [(400, error_body(400))])
    with pytest.raises(RuntimeError, match="^PROVIDER_ERROR$"):
        call(provider, web_search=False)
    assert len(sent) == 1


@pytest.mark.parametrize("text,level", [("說明彩虹", "SAFE"), ("通知synthetic@example.test", "SENSITIVE")])
def test_egress_enables_search_for_safe_and_sensitive(monkeypatch, text, level):
    calls = []

    async def cloud(provider, model, message, secret, *, web_search=False, reasoning_effort=None):
        calls.append((message, web_search))
        return providers.ProviderAnswer(text=message, sources=[{"url": SRC_A, "title": "〔遮罩_1〕"}])

    monkeypatch.setattr(egress, "call_provider", cloud)
    monkeypatch.setattr(egress, "get_secret", lambda *a, **kw: SecretStr(KEY))
    local = FakeLocal()

    async def run():
        decision = await classify(text, local, "BLOCK")
        assert decision.result.level == level
        return await egress.dispatch(
            decision, text, Target(provider="anthropic", model="m"), local, controls=ALLOW
        )

    result = asyncio.run(run())
    assert calls and all(flag is True for _, flag in calls)
    if level == "SENSITIVE":
        assert calls[0][0] == "通知〔遮罩_1〕" and result.answer == text
    # 來源不做占位符還原
    assert [s.model_dump() for s in result.sources] == [{"url": SRC_A, "title": "〔遮罩_1〕"}]


@pytest.mark.parametrize("bogus", ["str", "none", "text-none"])
def test_egress_rejects_non_provider_answer(monkeypatch, bogus):
    value = {"str": "純字串回答", "none": None}.get(bogus) or providers.ProviderAnswer(text=None, sources=[])

    async def cloud(*args, **kwargs):
        return value

    monkeypatch.setattr(egress, "call_provider", cloud)
    monkeypatch.setattr(egress, "get_secret", lambda *a, **kw: SecretStr(KEY))
    local = FakeLocal()

    async def run():
        decision = await classify("說明彩虹", local, "BLOCK")
        return await egress.dispatch(
            decision, "說明彩虹", Target(provider="openai", model="m"), local, controls=ALLOW
        )

    with pytest.raises(egress.DispatchFailure) as failure:
        asyncio.run(run())
    assert failure.value.code == "PROVIDER_ERROR"


@pytest.fixture
def endpoint(tmp_path, monkeypatch):
    from cryptography.fernet import Fernet

    vault = Vault(tmp_path / "vault.db", Fernet.generate_key())

    def make(provider, posts, mode="safe", action="BLOCK"):
        sent = wire(monkeypatch, provider, posts)
        vault.put(provider, SecretStr(KEY))
        app = create_app(
            web_dist=None,
            settings=Settings(_env_file=None, high_risk_action=action),
            vault=vault,
            ollama_transport=httpx.MockTransport(local_handler(mode)),
        )
        return TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1234)), sent

    return make


@pytest.mark.parametrize("provider", PROVIDERS)
def test_chat_sensitive_sends_masked_with_tools_and_returns_sources(endpoint, provider):
    client, sent = endpoint(provider, [(200, body(provider, text="通知〔遮罩_1〕", sources=[(SRC_A, "甲")]))])
    with client:
        result = client.post(
            "/v1/chat",
            json={
                "message": "通知demo@example.test",
                "target": {"provider": provider, "model": "synthetic-model"},
            },
        )
    assert result.status_code == 200
    data = result.json()
    assert data["route"] == "CLOUD_MASKED" and data["answer"] == "通知demo@example.test"
    assert data["sources"] == [{"url": SRC_A, "title": "甲"}]
    assert "demo@example.test" not in json.dumps(sent, ensure_ascii=False)
    assert tools_of(provider, sent[0]) == TOOLS[provider]
    contract_validator("ChatResponse").validate(data)


@pytest.mark.parametrize(
    "mode,action,route",
    [("failure", "BLOCK", "BLOCK"), ("failure", "LOCAL", "LOCAL"), ("injection", "BLOCK", "BLOCK")],
)
def test_chat_fault_zero_calls_and_empty_sources(endpoint, mode, action, route):
    client, sent = endpoint("anthropic", [], mode=mode, action=action)
    with client:
        result = client.post(
            "/v1/chat",
            json={"message": "合成一般問題", "target": {"provider": "anthropic", "model": "synthetic-model"}},
        )
    assert result.status_code == 200 and result.json()["route"] == route
    assert result.json()["sources"] == [] and sent == []
    contract_validator("ChatResponse").validate(result.json())


def test_contract_validator_is_draft_2020():
    assert isinstance(contract_validator("ChatResponse"), Draft202012Validator)
