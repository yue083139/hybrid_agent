"""本機處理：使用者選本地模型時一律本地回答（override-three-choices D4）。"""

import ast
import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from history_helpers import MemoryBackend
from pydantic import SecretStr
from test_block_review import ORIGIN

from hybrid_gateway import egress
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.providers import ProviderAnswer
from hybrid_gateway.vault import Vault

FLAG = "一段規則抓不到的合成敘述"
LOCAL = {"provider": "ollama", "model": "qwen3:4b"}
CLOUD = {"provider": "openai", "model": "m"}


def handler(state):
    def respond(request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(
                200, json={"details": {"format": "gguf"}, "model_info": {"general.architecture": "qwen3"}}
            )
        body = json.loads(request.content)
        content = "".join(m["content"] for m in body["messages"])
        if "format" not in body:
            if state.get("down"):
                return httpx.Response(503)
            return httpx.Response(200, json={"message": {"content": "本地回答"}, "done": True})
        if state.get("down"):
            raise httpx.ReadTimeout("合成")
        if "injection" in body["format"]["properties"]:
            verdict = {"injection": False, "evidence": ""}
        elif FLAG in content:
            verdict = {"level": "HIGH_RISK", "categories": ["COMPANY_CONFIDENTIAL"], "reason": ""}
        else:
            verdict = {"level": "SAFE", "categories": [], "reason": ""}
        return httpx.Response(
            200, json={"message": {"content": json.dumps(verdict)}, "done": True, "prompt_eval_count": 10}
        )

    return respond


@pytest.fixture(params=["BLOCK"])
def stack(tmp_path, monkeypatch, request):
    sent, state = [], {}

    async def cloud(provider, model, message, secret, **kwargs):
        sent.append(message)
        return ProviderAnswer(text="雲端回答", sources=[])

    monkeypatch.setattr(egress, "call_provider", cloud)
    vault = Vault(tmp_path / "vault.db", Fernet.generate_key())
    vault.put("openai", SecretStr("sk-" + "0" * 24))
    store = ConversationStore(MemoryBackend(), Fernet.generate_key())
    app = create_app(
        web_dist=None,
        history=store,
        settings=Settings(_env_file=None, data_dir=tmp_path, high_risk_action=request.param),
        vault=vault,
        ollama_transport=httpx.MockTransport(handler(state)),
    )
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1)) as client:
        yield client, sent, state, store


def test_local_target_answers_under_block_action(stack):
    client, sent, _, _ = stack
    body = client.post("/v1/chat", json={"message": FLAG, "target": LOCAL}, headers=ORIGIN).json()
    assert (body["level"], body["route"], body["answer"]) == ("HIGH_RISK", "LOCAL", "本地回答")
    cloud = client.post("/v1/chat", json={"message": FLAG, "target": CLOUD}, headers=ORIGIN).json()
    assert (cloud["route"], cloud["answer"]) == ("BLOCK", None)
    assert sent == []


def test_local_target_unavailable(stack):
    client, sent, state, _ = stack
    state["down"] = True
    body = client.post("/v1/chat", json={"message": FLAG, "target": LOCAL}, headers=ORIGIN).json()
    assert (body["route"], body["reason_code"], body["answer"]) == ("BLOCK", "LOCAL_UNAVAILABLE", None)
    assert sent == []


def conversation_send(client, cid, message, target):
    revision = client.get(f"/v1/conversations/{cid}", headers=ORIGIN).json()["revision"]
    body = {"request_id": str(uuid4()), "expected_revision": revision, "message": message, "target": target}
    return client.post(f"/v1/conversations/{cid}/chat", json=body, headers=ORIGIN)


def test_conversation_local_target_uses_lease_under_block_action(stack, monkeypatch):
    client, sent, _, store = stack
    calls = []
    original = store.run_with_lease

    async def spy(*args, **kwargs):
        calls.append(1)
        return await original(*args, **kwargs)

    monkeypatch.setattr(store, "run_with_lease", spy)
    cid = client.post("/v1/conversations", json={"target": CLOUD}, headers=ORIGIN).json()["id"]
    turn = conversation_send(client, cid, FLAG, LOCAL).json()["turn"]
    assert (turn["result"]["route"], turn["result"]["answer"]) == ("LOCAL", "本地回答")
    assert calls == [1] and sent == []


def test_conversation_local_target_unavailable(stack):
    client, sent, state, _ = stack
    state["down"] = True
    cid = client.post("/v1/conversations", json={"target": CLOUD}, headers=ORIGIN).json()["id"]
    turn = conversation_send(client, cid, FLAG, LOCAL).json()["turn"]
    assert (turn["result"]["route"], turn["result"]["reason_code"]) == ("BLOCK", "LOCAL_UNAVAILABLE")
    assert sent == []


def test_local_processing_then_cloud_turn_rejudges_history(stack):
    client, sent, _, _ = stack
    cid = client.post("/v1/conversations", json={"target": CLOUD}, headers=ORIGIN).json()["id"]
    conversation_send(client, cid, FLAG, LOCAL)
    current = client.get(f"/v1/conversations/{cid}", headers=ORIGIN).json()
    assert {k: current["target"][k] for k in LOCAL} == LOCAL
    patched = client.patch(
        f"/v1/conversations/{cid}",
        json={"expected_revision": current["revision"], "target": CLOUD},
        headers=ORIGIN,
    )
    assert patched.status_code == 200 and patched.json()["target"]["provider"] == "openai"
    nxt = conversation_send(client, cid, "普通的下一則", CLOUD).json()["turn"]
    # 本機處理輪次留在上下文並整段重判（design D4 v0.3.1）；重判仍高危即整次不出境。
    assert nxt["result"]["level"] == "HIGH_RISK" and nxt["context"]["included_turns"] == 1
    assert any(h["source"] == "HISTORY" for h in nxt["result"]["highlights"])
    assert sent == []


def test_answers_locally_single_source():
    source = Path(__file__).resolve().parents[1] / "src/hybrid_gateway/api/conversations.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module == "hybrid_gateway.egress"
        for alias in node.names
    }
    assert "answers_locally" in imported
    assert 'provider == "ollama"' not in source.read_text(encoding="utf-8")


def test_local_processing_writes_no_override_audit(stack, caplog):
    import logging

    caplog.set_level(logging.INFO)
    client, sent, _, _ = stack
    client.post("/v1/chat", json={"message": FLAG, "target": LOCAL}, headers=ORIGIN)
    cid = client.post("/v1/conversations", json={"target": CLOUD}, headers=ORIGIN).json()["id"]
    conversation_send(client, cid, FLAG, LOCAL)
    assert "override=true" not in caplog.text and sent == []
