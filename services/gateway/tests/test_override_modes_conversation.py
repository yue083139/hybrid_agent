"""會話路徑依覆寫 mode 重算（override-three-choices D7）；只用合成字詞，假雲端記錄收到的上下文。"""

import json
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from history_helpers import MemoryBackend
from pydantic import SecretStr
from test_block_review import ORIGIN, SAFE_VERDICT, digest

from hybrid_gateway import egress
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.providers import ProviderAnswer
from hybrid_gateway.vault import Vault

CLOUD = {"provider": "openai", "model": "m"}
LOCAL = {"provider": "ollama", "model": "qwen3:4b"}
HIGH = {"level": "HIGH_RISK", "categories": ["COMPANY_CONFIDENTIAL"], "reason": ""}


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
            return httpx.Response(200, json={"message": {"content": "本機答案"}, "done": True})
        aggregate = '"role"' in content
        if "injection" in body["format"]["properties"]:
            verdict = {"injection": False, "evidence": ""}
        elif state.get("row_flag") and state["row_flag"] in content and not aggregate:
            verdict = HIGH
        elif aggregate and all(word in content for word in state.get("cross", ["\0"])):
            verdict = HIGH
        else:
            verdict = SAFE_VERDICT
        return httpx.Response(
            200, json={"message": {"content": json.dumps(verdict)}, "done": True, "prompt_eval_count": 10}
        )

    return respond


@pytest.fixture
def stack(tmp_path, monkeypatch):
    sent, state = [], {}

    async def cloud(provider, model, message, secret, **kwargs):
        sent.append(message)
        return ProviderAnswer(text="雲端回答", sources=[])

    monkeypatch.setattr(egress, "call_provider", cloud)
    monkeypatch.setattr(egress, "get_secret", lambda *a, **kw: SecretStr("sk-" + "0" * 24))
    vault = Vault(tmp_path / "vault.db", Fernet.generate_key())
    app = create_app(
        web_dist=None,
        history=ConversationStore(MemoryBackend(), Fernet.generate_key()),
        vault=vault,
        settings=Settings(_env_file=None, high_risk_action="LOCAL"),
        ollama_transport=httpx.MockTransport(handler(state)),
    )
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1234)) as client:
        cid = client.post("/v1/conversations", json={"target": CLOUD}, headers=ORIGIN).json()["id"]
        yield Talk(client, cid), sent, state, vault


class Talk:
    def __init__(self, client, cid):
        self.client, self.cid = client, cid

    def send(self, message, *, target=CLOUD, marks=(), override=None):
        revision = self.client.get(f"/v1/conversations/{self.cid}", headers=ORIGIN).json()["revision"]
        body = {
            "request_id": str(uuid4()),
            "expected_revision": revision,
            "message": message,
            "target": target,
        }
        if marks:
            body["marks"] = list(marks)
        if override is not None:
            body["override"] = override
        return self.client.post(f"/v1/conversations/{self.cid}/chat", json=body, headers=ORIGIN)


def result(response):
    return response.json()["turn"]["result"]


def ack(message, first, mode, marks=()):
    return {
        "mode": mode,
        "content_sha256": digest(message, marks),
        "acknowledged_reason": first["reason_code"],
        "acknowledged_categories": first["categories"],
    }


def rows(payload):
    return [row["content"] for row in json.loads(payload)]


def test_conversation_override_keeps_first_pass_rows(stack):
    talk, sent, state, _ = stack
    for n in range(1, 10):
        talk.send(f"第{n}輪：藍鯨" if n == 5 else f"第{n}輪：普通內容")
    talk.send("第10輪：本機處理", target=LOCAL)
    assert len(sent) == 9
    state["row_flag"] = "藍鯨"
    message = "當則訊息"
    first = result(talk.send(message))
    assert first["level"] == "HIGH_RISK" and len(sent) == 9
    ok = talk.send(message, override=ack(message, first, "MASK_ALL"))
    assert ok.status_code == 200 and result(ok)["reason_code"] == "USER_OVERRIDE" and len(sent) == 10
    # 首判視窗為第 4～11 輪（第 11 輪是剛才被擋、走本地的當則）；排除第 10、11 輪後不得往前補第 3 輪。
    contents = rows(sent[-1])
    users = contents[0::2]
    assert len(contents) == 13 and users[-1] == message
    assert users[0] == "第4輪：普通內容" and users[2:-1] == [f"第{n}輪：普通內容" for n in (6, 7, 8, 9)]
    assert users[1].startswith("〔遮罩_") and "藍鯨" not in sent[-1]
    assert "第3輪" not in sent[-1] and "第10輪" not in sent[-1]


def test_history_highlight_even_when_current_high_risk(stack):
    talk, sent, _, vault = stack
    talk.send("鳳凰計畫的簡介")
    assert len(sent) == 1
    vault.add_rule("deny", "鳳凰計畫")
    message = "下季報價請保密"
    marks = [{"start": 0, "end": 4, "action": "BLOCK"}]
    first = result(talk.send(message, marks=marks))
    assert first["reason_code"] == "USER_BLOCK"
    assert any(h["source"] == "HISTORY" for h in first["highlights"])
    ok = talk.send(message, marks=marks, override=ack(message, first, "RAW", marks))
    assert ok.status_code == 200 and "鳳凰計畫" in sent[-1] and "下季報價" in sent[-1]


def test_conversation_raw_history_red_leaves_raw(stack):
    talk, sent, _, vault = stack
    talk.send("鳳凰計畫的簡介")
    vault.add_rule("deny", "鳳凰計畫")
    message = "普通的下一則"
    first = result(talk.send(message))
    assert first["level"] == "HIGH_RISK" and len(sent) == 1
    ok = talk.send(message, override=ack(message, first, "RAW"))
    assert ok.status_code == 200 and "鳳凰計畫" in sent[-1]
    mask_all = talk.send(message, override=ack(message, first, "MASK_ALL"))
    assert mask_all.status_code == 200 and "鳳凰計畫" not in sent[-1]


def test_conversation_mask_all_aggregate_block_masks_rows(stack):
    talk, sent, state, _ = stack
    talk.send("甲方資料")
    state["cross"] = ["甲方", "乙方"]
    message = "乙方資料"
    first = result(talk.send(message))
    assert first["level"] == "HIGH_RISK" and len(sent) == 1
    ok = talk.send(message, override=ack(message, first, "MASK_ALL"))
    assert ok.status_code == 200 and len(rows(sent[-1])) == 3
    assert "甲方" not in sent[-1] and "乙方" not in sent[-1]


# ── UI4 已完成輪次標記端點 ──


def patch_marks(talk, request_id, marks, revision=None):
    if revision is None:
        revision = talk.client.get(f"/v1/conversations/{talk.cid}", headers=ORIGIN).json()["revision"]
    return talk.client.patch(
        f"/v1/conversations/{talk.cid}/turns/{request_id}/marks",
        json={"expected_revision": revision, "marks": marks},
        headers=ORIGIN,
    )


def test_patch_turn_marks_affects_next_context(stack):
    talk, sent, _, _ = stack
    first = talk.send("請假的是王小明").json()["turn"]
    assert len(sent) == 1 and "王小明" in sent[0]
    response = patch_marks(talk, first["request_id"], [{"start": 4, "end": 7, "action": "MASK"}])
    assert response.status_code == 200 and len(sent) == 1
    turn = response.json()["turns"][0]
    assert turn["marks"] == [] and turn["revised_marks"] == [{"start": 4, "end": 7, "action": "MASK"}]
    from test_cloud_web_search import contract_validator

    contract_validator("Conversation").validate(response.json())
    talk.send("下一則")
    assert len(sent) == 2 and "王小明" not in sent[1]


def test_patch_turn_marks_rejects_pending_and_invalid(stack, monkeypatch):
    talk, sent, _, _ = stack
    done = talk.send("請假的是王小明").json()["turn"]
    assert (
        patch_marks(talk, done["request_id"], [{"start": 0, "end": 99, "action": "MASK"}]).status_code == 422
    )
    stale = patch_marks(talk, done["request_id"], [], revision=0)
    assert stale.status_code == 409 and stale.json() == {"code": "REVISION_CONFLICT"}
    missing = patch_marks(talk, str(uuid4()), [])
    assert missing.status_code == 404 and missing.json() == {"code": "TURN_NOT_FOUND"}

    async def broken(*args, **kwargs):
        raise RuntimeError("合成供應商故障")

    monkeypatch.setattr(egress, "call_provider", broken)
    failed = talk.send("第二則").json()
    turns = talk.client.get(f"/v1/conversations/{talk.cid}", headers=ORIGIN).json()["turns"]
    not_done = next(t for t in turns if t["status"] != "completed")
    response = patch_marks(talk, not_done["request_id"], [])
    assert response.status_code == 409 and response.json() == {"code": "TURN_NOT_COMPLETED"}, failed


def test_patch_turn_marks_busy_when_reserved(stack):
    from hybrid_gateway.conversation_models import ConversationChat

    talk, _, _, _ = stack
    done = talk.send("請假的是王小明").json()["turn"]
    store = talk.client.app.state.history
    revision = talk.client.get(f"/v1/conversations/{talk.cid}", headers=ORIGIN).json()["revision"]
    body = ConversationChat(
        request_id=str(uuid4()), expected_revision=revision, message="保留中", target=CLOUD
    )
    talk.client.portal.call(store.reserve, talk.cid, body)
    response = patch_marks(talk, done["request_id"], [])
    assert response.status_code == 409 and response.json() == {"code": "CONVERSATION_BUSY"}


def test_patch_turn_marks_keeps_idempotency(stack):
    talk, sent, _, _ = stack
    revision = talk.client.get(f"/v1/conversations/{talk.cid}", headers=ORIGIN).json()["revision"]
    body = {
        "request_id": str(uuid4()),
        "expected_revision": revision,
        "message": "請假的是王小明",
        "target": CLOUD,
    }
    first = talk.client.post(f"/v1/conversations/{talk.cid}/chat", json=body, headers=ORIGIN).json()
    assert (
        patch_marks(talk, body["request_id"], [{"start": 4, "end": 7, "action": "MASK"}]).status_code == 200
    )
    again = talk.client.post(f"/v1/conversations/{talk.cid}/chat", json=body, headers=ORIGIN)
    assert again.status_code == 200 and again.json()["turn"]["request_id"] == first["turn"]["request_id"]
    assert len(sent) == 1


def test_aggregate_block_outside_rows_zero_egress(stack, monkeypatch):
    from hybrid_gateway import conversation_context
    from hybrid_gateway.models import Highlight

    talk, sent, state, _ = stack
    talk.send("甲方資料")
    original = conversation_context.FirstPass

    def stray(rows, row_marks, keys, boundaries, decisions, aggregate):
        end = boundaries[-1][-1]
        aggregate.result.highlights.append(
            Highlight(start=end + 5, end=end + 9, kind="BLOCK", source="MODEL_CHUNK")
        )
        return original(rows, row_marks, keys, boundaries, decisions, aggregate)

    monkeypatch.setattr(conversation_context, "FirstPass", stray)
    state["row_flag"] = "藍鯨"
    message = "藍鯨計畫"
    first = result(talk.send(message))
    assert first["level"] == "HIGH_RISK" and len(sent) == 1
    response = talk.send(message, override=ack(message, first, "MASK_ALL"))
    assert len(sent) == 1, response.status_code
