"""本地回答思考分欄、截斷、不出境與不入日誌；只用合成文字，假雲端記錄收到的訊息。"""

import asyncio
import json
import logging
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from history_helpers import MemoryBackend
from pydantic import SecretStr

from hybrid_gateway import egress
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.models import ChatResponse
from hybrid_gateway.ollama_client import OllamaClient
from hybrid_gateway.providers import ProviderAnswer
from hybrid_gateway.vault import Vault

MARK = "合成思考標記"
THINKING = MARK + "：先想一下彩虹的成因。"
LOCAL = {"provider": "ollama", "model": "synthetic"}
CLOUD = {"provider": "openai", "model": "synthetic"}
ABSENT = object()


def handler(state):
    def handle(request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(
                200, json={"details": {"format": "gguf"}, "model_info": {"general.architecture": "qwen3"}}
            )
        body = json.loads(request.content)
        if "format" in body:
            state["structured"].append(body)
            if "injection" in body["format"]["properties"]:
                value = {"injection": False, "evidence": ""}
            else:
                value = {"level": "SAFE", "categories": [], "reason": ""}
            return httpx.Response(
                200, json={"message": {"content": json.dumps(value)}, "done": True, "prompt_eval_count": 10}
            )
        state["answers"].append(body)
        message = {"role": "assistant", "content": state.get("content", "合成正文")}
        if state.get("thinking", ABSENT) is not ABSENT:
            message["thinking"] = state["thinking"]
        return httpx.Response(200, json={"message": message, "done": True})

    return handle


@pytest.fixture
def stack(tmp_path, monkeypatch):
    sent = []
    state = {"structured": [], "answers": [], "thinking": THINKING}

    async def cloud(provider, model, message, secret, **kwargs):
        sent.append(message)
        return ProviderAnswer(text="合成雲端回答", sources=[])

    monkeypatch.setattr(egress, "call_provider", cloud)
    monkeypatch.setattr(egress, "get_secret", lambda *a, **kw: SecretStr("sk-" + "0" * 24))
    app = create_app(
        web_dist=None,
        history=ConversationStore(MemoryBackend(), Fernet.generate_key()),
        vault=Vault(tmp_path / "vault.db", Fernet.generate_key()),
        settings=Settings(_env_file=None, high_risk_action="LOCAL"),
        ollama_transport=httpx.MockTransport(handler(state)),
    )
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1234)) as client:
        yield client, sent, state


def chat(client, target=LOCAL, message="請用一句話說明什麼是彩虹。"):
    return client.post("/v1/chat", json={"message": message, "target": target})


def test_answer_request_omits_think_and_splits_fields(stack):
    client, sent, state = stack
    response = chat(client)
    body = response.json()
    assert response.status_code == 200 and body["route"] == "LOCAL"
    assert body["answer"] == "合成正文" and body["thinking"] == THINKING
    assert state["answers"] and all("think" not in request for request in state["answers"])
    assert sent == []


def test_classifier_call_keeps_think_false(stack):
    client, _, state = stack
    chat(client)
    assert state["structured"] and all(request["think"] is False for request in state["structured"])


@pytest.mark.parametrize("value", [ABSENT, "", None, 123])
def test_missing_or_invalid_thinking_is_null(stack, value):
    client, _, state = stack
    state["thinking"] = value
    body = chat(client).json()
    assert body["route"] == "LOCAL" and body["answer"] == "合成正文" and body["thinking"] is None


def test_long_thinking_truncated_without_error_or_log(stack, caplog):
    caplog.set_level(logging.DEBUG)
    client, _, state = stack
    state["thinking"] = MARK + "思" * 40000
    response = chat(client)
    assert response.status_code == 200
    assert len(response.json()["thinking"]) == 32000
    assert MARK not in caplog.text


def test_cloud_route_has_null_thinking(stack):
    client, sent, _ = stack
    body = chat(client, CLOUD).json()
    assert body["route"] == "CLOUD" and body["thinking"] is None and len(sent) == 1


def test_model_normalizes_without_raising():
    base = {"level": "SAFE", "categories": [], "spans": [], "reason_code": "CLEAN", "sources": []}
    cloud = ChatResponse(**base, route="CLOUD", answer="合成", requested_provider="openai", thinking=THINKING)
    assert cloud.thinking is None
    local = {**base, "route": "LOCAL", "answer": "合成", "requested_provider": "ollama"}
    assert len(ChatResponse(**local, thinking="思" * 40000).thinking) == 32000
    legacy = ChatResponse(**local)
    assert legacy.thinking is None


def test_ollama_client_clips_thinking_before_model_layer():
    # 模型層也會截；此處直接驗 OllamaClient，單獨拿掉其截斷時要轉紅。
    state = {"structured": [], "answers": [], "thinking": "思" * 40000}

    async def scenario():
        client = OllamaClient("http://127.0.0.1:11434", "synthetic", httpx.MockTransport(handler(state)))
        try:
            return await client.answer("合成問題")
        finally:
            await client.client.aclose()

    answer = asyncio.run(scenario())
    assert answer.text == "合成正文"
    assert len(answer.thinking) == 32000


def send(client, cid, revision, target, message):
    return client.post(
        f"/v1/conversations/{cid}/chat",
        json={
            "request_id": str(uuid4()),
            "expected_revision": revision,
            "message": message,
            "target": target,
        },
    )


def test_conversation_thinking_saved_but_never_in_cloud_context(stack, caplog):
    caplog.set_level(logging.DEBUG)
    client, sent, _ = stack
    cid = client.post("/v1/conversations", json={"target": LOCAL}).json()["id"]
    first = send(client, cid, 0, LOCAL, "第一則合成問題")
    assert first.status_code == 200 and first.json()["turn"]["result"]["thinking"] == THINKING
    second = send(client, cid, first.json()["revision"], CLOUD, "第二則合成問題")
    assert second.status_code == 200 and len(sent) == 1
    assert MARK not in sent[0] and "合成正文" in sent[0]
    saved = client.get(f"/v1/conversations/{cid}").json()["turns"]
    assert saved[0]["result"]["thinking"] == THINKING and saved[1]["result"]["thinking"] is None
    assert MARK not in caplog.text


def test_conversation_long_thinking_completes(stack, caplog):
    caplog.set_level(logging.DEBUG)
    client, _, state = stack
    state["thinking"] = MARK + "思" * 40000
    cid = client.post("/v1/conversations", json={"target": LOCAL}).json()["id"]
    response = send(client, cid, 0, LOCAL, "合成問題")
    assert response.status_code == 200
    assert len(response.json()["turn"]["result"]["thinking"]) == 32000
    assert client.get(f"/v1/conversations/{cid}").json()["turns"][0]["status"] == "completed"
    assert MARK not in caplog.text
