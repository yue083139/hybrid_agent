"""會話路徑的標記傳播、覆寫排除未出境輪次與合併後核對；只用合成字詞，假雲端記錄收到的上下文。"""

import json
import logging
import re
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from history_helpers import MemoryBackend
from pydantic import SecretStr
from test_block_review import CONTRACT, KEY, ORIGIN, PHRASE, SAFE_VERDICT, ack

from hybrid_gateway import egress
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.conversation_models import ConversationTurn
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.providers import ProviderAnswer
from hybrid_gateway.vault import Vault

TARGET = {"provider": "openai", "model": "synthetic"}
FLAG = "一段規則抓不到的合成敘述"


def local_handler(state):
    def handler(request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(
                200, json={"details": {"format": "gguf"}, "model_info": {"general.architecture": "qwen3"}}
            )
        body = json.loads(request.content)
        content = "".join(m["content"] for m in body["messages"])
        if "format" not in body:
            return httpx.Response(
                200, json={"message": {"content": state.get("local", "本機答案")}, "done": True}
            )
        if "injection" in body["format"]["properties"]:
            verdict = {"injection": False, "evidence": ""}
        elif FLAG in content:
            verdict = {"level": "HIGH_RISK", "categories": ["COMPANY_CONFIDENTIAL"], "reason": ""}
        else:
            verdict = SAFE_VERDICT
        return httpx.Response(
            200, json={"message": {"content": json.dumps(verdict)}, "done": True, "prompt_eval_count": 10}
        )

    return handler


@pytest.fixture
def stack(tmp_path, monkeypatch):
    sent = []
    state = {}

    async def cloud(provider, model, message, secret, **kwargs):
        sent.append(message)
        last = json.loads(message)[-1]["content"]
        # 雲端回答引用占位符，本機還原後存進歷史，下一輪的助手列即含原文。
        return ProviderAnswer(text="收到 " + " ".join(re.findall(r"〔遮罩_\d+〕", last)), sources=[])

    monkeypatch.setattr(egress, "call_provider", cloud)
    monkeypatch.setattr(egress, "get_secret", lambda *a, **kw: SecretStr("sk-" + "0" * 24))
    vault = Vault(tmp_path / "vault.db", Fernet.generate_key())
    app = create_app(
        web_dist=None,
        history=ConversationStore(MemoryBackend(), Fernet.generate_key()),
        vault=vault,
        settings=Settings(_env_file=None, high_risk_action="LOCAL"),
        ollama_transport=httpx.MockTransport(local_handler(state)),
    )
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1234)) as client:
        convo = client.post("/v1/conversations", json={"target": TARGET}, headers=ORIGIN).json()
        yield Session(client, convo["id"]), sent, state, vault


class Session:
    def __init__(self, client, cid):
        self.client, self.cid, self.revision = client, cid, 0

    def send(self, message, *, marks=(), override=None, request_id=None):
        body = {
            "request_id": request_id or str(uuid4()),
            "expected_revision": self.revision,
            "message": message,
            "target": TARGET,
        }
        if marks:
            body["marks"] = list(marks)
        if override is not None:
            body["override"] = override
        response = self.client.post(f"/v1/conversations/{self.cid}/chat", json=body, headers=ORIGIN)
        if response.status_code == 200:
            self.revision = response.json()["revision"]
        else:
            self.revision = self.client.get(f"/v1/conversations/{self.cid}").json()["revision"]
        return response, body


def result(response):
    return response.json()["turn"]["result"]


def test_masked_value_quoted_by_cloud_answer_not_resent(stack):
    session, sent, _, _ = stack
    first, _ = session.send("王小明請假", marks=[{"start": 0, "end": 3, "action": "MASK"}])
    assert "王小明" in result(first)["answer"] and "王小明" not in sent[0]
    session.send("下一則")
    assert len(sent) == 2 and "王小明" not in sent[1]


def test_masked_value_propagates_beyond_window(stack):
    session, sent, _, _ = stack
    session.send("王小明請假", marks=[{"start": 0, "end": 3, "action": "MASK"}])
    for n in range(9):
        session.send(f"第{n + 2}則：王小明的事")
    turns = session.client.get(f"/v1/conversations/{session.cid}").json()["turns"]
    assert len(turns) == 10 and turns[-1]["context"]["omitted_turns"] >= 1
    assert len(sent) == 10 and all("王小明" not in body for body in sent)


def test_red_mark_blocks_next_turn_from_history(stack):
    session, sent, _, _ = stack
    first, _ = session.send("下季報價請保密", marks=[{"start": 0, "end": 4, "action": "BLOCK"}])
    assert result(first)["reason_code"] == "USER_BLOCK" and sent == []
    second, _ = session.send("普通的下一則")
    body = result(second)
    assert body["level"] == "HIGH_RISK" and sent == []
    assert any(h["source"] == "HISTORY" and (h["start"], h["end"]) == (0, 6) for h in body["highlights"])


def test_override_excludes_local_turns(stack):
    session, sent, state, _ = stack
    state["local"] = "本機答案甲"
    blocked, _ = session.send("設定 " + KEY)
    assert result(blocked)["route"] == "LOCAL" and sent == []
    second, _ = session.send("普通的下一則")
    verdict = result(second)
    assert verdict["reason_code"] == "CREDENTIAL" and sent == []
    assert any(h["source"] == "HISTORY" for h in verdict["highlights"])
    message = "普通的下一則"
    value = ack(message, "CREDENTIAL", verdict["categories"], phrase=PHRASE)
    third, _ = session.send(message, override=value)
    assert third.status_code == 200 and result(third)["reason_code"] == "USER_OVERRIDE"
    assert len(sent) == 1 and KEY not in sent[0] and "本機答案甲" not in sent[0] and "設定" not in sent[0]
    assert json.loads(sent[0])[-1]["content"] == message


def test_override_keeps_history_pii_masked(stack):
    session, sent, _, vault = stack
    session.send("請回覆 synthetic@example.test")
    vault.add_rule("deny", "鳳凰計畫")
    message = "鳳凰計畫的簡介"
    blocked, _ = session.send(message)
    assert result(blocked)["reason_code"] == "USER_BLOCK"
    ok, _ = session.send(message, override=ack(message, "USER_BLOCK", result(blocked)["categories"]))
    assert ok.status_code == 200 and len(sent) == 2
    assert "synthetic@example.test" not in sent[1] and "鳳凰計畫" not in sent[1]


def test_override_checked_after_merge(stack):
    session, sent, _, _ = stack
    first_blocked, _ = session.send(CONTRACT)
    verdict = result(first_blocked)
    assert verdict["reason_code"] == "SEMANTIC_RULE"
    session.send(CONTRACT, override=ack(CONTRACT, "SEMANTIC_RULE", verdict["categories"]))
    assert len(sent) == 1
    merged, _ = session.send(FLAG)
    merged_verdict = result(merged)
    assert merged_verdict["reason_code"] == "SEMANTIC_RULE"
    assert {"CONTRACT", "COMPANY_CONFIDENTIAL"} <= set(merged_verdict["categories"])
    wrong, _ = session.send(FLAG, override=ack(FLAG, "MODEL_FLAGGED", merged_verdict["categories"]))
    assert wrong.status_code == 409 and wrong.json() == {"code": "OVERRIDE_STALE"} and len(sent) == 1
    ok, _ = session.send(FLAG, override=ack(FLAG, "SEMANTIC_RULE", merged_verdict["categories"]))
    assert ok.status_code == 200 and len(sent) == 2


def test_credential_override_without_phrase_422(stack):
    session, sent, _, _ = stack
    message = "設定 " + KEY
    verdict = result(session.send(message)[0])
    missing, _ = session.send(message, override=ack(message, "CREDENTIAL", verdict["categories"]))
    assert missing.status_code == 422 and missing.json() == {"code": "OVERRIDE_CONFIRMATION_REQUIRED"}
    assert sent == []


def test_current_highlights_use_current_code_points(stack):
    session, _, _, _ = stack
    session.send("先前一則")
    message = "請回覆 synthetic@example.test"
    body = result(session.send(message)[0])
    start = message.index("synthetic")
    assert any(h["kind"] == "MASK" and h["start"] == start for h in body["highlights"])
    assert all(h["end"] <= len(message) for h in body["highlights"])


def test_idempotent_resend_with_different_marks_conflicts(stack):
    session, _, _, _ = stack
    first, body = session.send("王小明請假", marks=[{"start": 0, "end": 3, "action": "MASK"}])
    assert first.status_code == 200
    again = session.client.post(
        f"/v1/conversations/{session.cid}/chat", json={**body, "marks": []}, headers=ORIGIN
    )
    assert again.status_code == 409 and again.json() == {"code": "REQUEST_CONFLICT"}


def test_turn_marks_saved(stack):
    session, _, _, _ = stack
    marks = [{"start": 0, "end": 3, "action": "MASK"}]
    first, _ = session.send("王小明請假", marks=marks)
    assert first.json()["turn"]["marks"] == marks


def test_override_on_local_target_rejected(stack):
    session, sent, _, _ = stack
    body = {
        "request_id": str(uuid4()),
        "expected_revision": 0,
        "message": "文字",
        "target": {"provider": "ollama", "model": "m"},
        "override": ack("文字", "CLASSIFIER_UNAVAILABLE"),
    }
    response = session.client.post(f"/v1/conversations/{session.cid}/chat", json=body, headers=ORIGIN)
    assert response.status_code == 422 and sent == []


def test_legacy_turn_without_new_fields_readable():
    turn = ConversationTurn.model_validate(
        {
            "request_id": str(uuid4()),
            "message": "舊輪次",
            "target": TARGET,
            "status": "completed",
            "result": {
                "answer": "舊答案",
                "level": "SAFE",
                "categories": [],
                "spans": [],
                "reason_code": "CLEAN",
                "route": "CLOUD",
                "requested_provider": "openai",
                "sources": [],
            },
            "context": {"included_turns": 0, "omitted_turns": 0, "input_characters": 10},
            "error_code": None,
            "created_at": "2026-12-05T00:00:00Z",
        }
    )
    assert turn.marks == [] and turn.result.highlights == []


def test_current_mark_literal_masks_earlier_rows(stack):
    session, sent, _, _ = stack
    session.send("王小明是誰")
    session.send("王小明請假", marks=[{"start": 0, "end": 3, "action": "MASK"}])
    assert len(sent) == 2 and "王小明" in sent[0] and "王小明" not in sent[1]


def test_conversation_override_audited_even_when_provider_fails(stack, caplog, monkeypatch):
    session, _, _, vault = stack

    async def failing(provider, model, message, secret, **kwargs):
        raise RuntimeError("合成供應商故障")

    monkeypatch.setattr(egress, "call_provider", failing)
    caplog.set_level(logging.INFO)
    vault.add_rule("deny", "鳳凰計畫")
    message = "鳳凰計畫的簡介"
    blocked, _ = session.send(message)
    failed, _ = session.send(message, override=ack(message, "USER_BLOCK", result(blocked)["categories"]))
    assert failed.status_code == 502 and failed.json() == {"code": "PROVIDER_ERROR"}
    assert "override=true" in caplog.text and "original_reason=USER_BLOCK" in caplog.text
    assert "鳳凰計畫" not in caplog.text
