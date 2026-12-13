"""streaming-replies 驗收：串流端點的判定先行、事件文法、前置檢查、本地中途失敗、日誌。

對應 design D1、D2、D4、D6、D8。

全部合成資料；雲端以替身取代，不連任何外部主機。
"""

import logging
import re
from types import MappingProxyType

import pytest
from streaming_helpers import (
    CLOUD,
    EMAIL,
    FLAG,
    LOCAL,
    ORIGIN,
    SAFE,
    SENSITIVE,
    StreamStack,
    chat_json,
    chat_stream,
    contract,
    conversation_body,
    conversation_json,
    conversation_stream,
    deltas,
    last_turn,
    new_conversation,
    parse_events,
)

from hybrid_gateway.provider_controls import FACTORY, PROVIDERS, Snapshot

ENDPOINTS = ["chat", "conversation"]


@pytest.fixture
def stack(tmp_path, monkeypatch):
    return StreamStack(tmp_path, monkeypatch)


def run(client, endpoint, message=SAFE, target=CLOUD, **extra):
    """回 (response, events 或 None, cid)。"""
    if endpoint == "chat":
        r = chat_stream(client, message, target, **extra)
        cid = None
    else:
        cid, revision = new_conversation(client)
        r = conversation_stream(client, cid, conversation_body(revision, message, target, **extra))
    events = (
        parse_events(r.text) if r.headers.get("content-type", "").startswith("text/event-stream") else None
    )
    return r, events, cid


def result_of(endpoint, events):
    name, data = events[-1]
    assert name == "done"
    if endpoint == "chat":
        contract("ChatResponse", data)
        return data
    contract("ConversationChatResponse", data)
    return data["turn"]["result"]


def assert_grammar(events):
    names = [name for name, _ in events]
    assert names and names[-1] in {"done", "error"}
    assert all(name == "delta" for name in names[:-1]), names
    for name, data in events:
        if name == "delta":
            contract("StreamDelta", data)
        if name == "error":
            contract("ErrorBody", data)


# D1：判定先行、判定器故障零出境


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("fault", ["timeout", "exception", "json"])
@pytest.mark.parametrize("action", ["LOCAL", "BLOCK"])
def test_stream_endpoints_classifier_fault_zero_egress(tmp_path, monkeypatch, endpoint, fault, action):
    stack = StreamStack(tmp_path, monkeypatch, high_risk_action=action)
    stack.state["classifier_fault"] = fault
    with stack.client() as client:
        r, events, _ = run(client, endpoint)
    assert r.status_code == 200 and events is not None
    assert_grammar(events)
    result = result_of(endpoint, events)
    assert result["level"] == "HIGH_RISK"
    assert result["route"] == ("LOCAL" if action == "LOCAL" else "BLOCK")
    if result["route"] == "BLOCK":
        assert [name for name, _ in events] == ["done"]
    else:
        assert deltas(events) == result["answer"]
    assert stack.cloud_calls == [] and stack.sent == []


@pytest.mark.parametrize(
    ("endpoint", "request_kind", "status"),
    [
        ("chat", "foreign_origin", 403),
        ("conversation", "foreign_origin", 403),
        ("chat", "missing_body", 422),
        ("conversation", "missing_body", 422),
        ("conversation", "unknown_conversation", 404),
        ("conversation", "text_plain", 415),
        ("chat", "text_plain", 422),
    ],
)
def test_stream_pre_dispatch_errors_are_json(stack, endpoint, request_kind, status):
    with stack.client() as client:
        cid, revision = new_conversation(client)
        path = "/v1/chat/stream" if endpoint == "chat" else f"/v1/conversations/{cid}/chat/stream"
        body = {"message": SAFE, "target": CLOUD} if endpoint == "chat" else conversation_body(revision)
        if request_kind == "foreign_origin":
            r = client.post(path, json=body, headers={"Origin": "http://evil.example"})
        elif request_kind == "missing_body":
            r = client.post(path, headers={**ORIGIN, "Content-Type": "application/json"})
        elif request_kind == "unknown_conversation":
            r = client.post(
                "/v1/conversations/00000000-0000-4000-8000-000000000000/chat/stream",
                json=body,
                headers=ORIGIN,
            )
        else:
            import json

            r = client.post(path, content=json.dumps(body), headers={**ORIGIN, "Content-Type": "text/plain"})
    assert r.status_code == status
    assert not r.headers.get("content-type", "").startswith("text/event-stream")
    assert r.headers.get("content-type", "").startswith("application/json")
    if request_kind == "unknown_conversation":
        # 路由未註冊時框架也回 404，故須核錯誤碼才能區分
        assert r.json() == {"code": "CONVERSATION_NOT_FOUND"}
    assert stack.cloud_calls == []


# D2：事件文法


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("outcome", ["CLOUD", "CLOUD_MASKED", "LOCAL", "BLOCK", "error"])
def test_stream_event_grammar(tmp_path, monkeypatch, endpoint, outcome):
    stack = StreamStack(tmp_path, monkeypatch, high_risk_action="BLOCK")
    stack.cloud_chunks = ["第一段", "，第二段", "，第三段。"]
    message, target = {
        "CLOUD": (SAFE, CLOUD),
        "CLOUD_MASKED": (SENSITIVE, CLOUD),
        "LOCAL": (SAFE, LOCAL),
        "BLOCK": (FLAG, CLOUD),
        "error": (SAFE, CLOUD),
    }[outcome]
    stack.cloud_error = outcome == "error"
    stack.state["local_chunks"] = ["本地", "第二段"]
    with stack.client() as client:
        r, events, cid = run(client, endpoint, message, target)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        assert r.headers["cache-control"] == "no-store"
        assert_grammar(events)
        if outcome == "error":
            assert events[-1] == ("error", {"code": "PROVIDER_ERROR"})
            if cid:
                turn = last_turn(client, cid)
                assert turn["status"] == "failed" and turn["error_code"] == "PROVIDER_ERROR"
            return
        result = result_of(endpoint, events)
        assert result["route"] == outcome
        if outcome == "BLOCK":
            assert [name for name, _ in events] == ["done"]
        else:
            assert len([name for name, _ in events if name == "delta"]) >= 2
            assert deltas(events) == result["answer"]
        assert "stopped" not in result


def test_conversation_replay_sends_only_done(stack):
    with stack.client() as client:
        cid, revision = new_conversation(client)
        body = conversation_body(revision)
        first = parse_events(conversation_stream(client, cid, body).text)
        calls = len(stack.cloud_calls)
        again = parse_events(conversation_stream(client, cid, body).text)
    assert [name for name, _ in again] == ["done"]
    assert again[-1][1]["turn"] == first[-1][1]["turn"]
    assert len(stack.cloud_calls) == calls


# D1 前置流程共用、D4 與非串流同一路由


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("message", [SAFE, SENSITIVE])
def test_stream_and_json_preflow_equivalent(tmp_path, monkeypatch, endpoint, message):
    stack = StreamStack(tmp_path, monkeypatch)
    with stack.client() as client:
        if endpoint == "chat":
            chat_json(client, message)
            chat_stream(client, message)
        else:
            cid, revision = new_conversation(client)
            conversation_json(client, cid, conversation_body(revision, message))
            cid, revision = new_conversation(client)
            conversation_stream(client, cid, conversation_body(revision, message))
    (kind_a, *json_call), (kind_b, *stream_call) = stack.cloud_calls
    assert (kind_a, kind_b) == ("json", "stream")
    assert json_call == stream_call
    if message == SENSITIVE:
        assert EMAIL not in stack.sent[1]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize(
    ("message", "target", "action"),
    [
        (SAFE, CLOUD, "LOCAL"),
        (SENSITIVE, CLOUD, "LOCAL"),
        (FLAG, CLOUD, "LOCAL"),
        (FLAG, CLOUD, "BLOCK"),
        (SAFE, LOCAL, "LOCAL"),
    ],
)
def test_dispatch_stream_matches_dispatch(tmp_path, monkeypatch, endpoint, message, target, action):
    stack = StreamStack(tmp_path, monkeypatch, high_risk_action=action)
    stack.cloud_chunks = [f"回覆引用〔遮罩_1〕與 {EMAIL[:3]}", "結尾。"]
    with stack.client() as client:
        if endpoint == "chat":
            expected = chat_json(client, message, target).json()
            events = parse_events(chat_stream(client, message, target).text)
            actual = events[-1][1]
        else:
            cid, revision = new_conversation(client)
            expected = conversation_json(client, cid, conversation_body(revision, message, target)).json()[
                "turn"
            ]["result"]
            cid, revision = new_conversation(client)
            events = parse_events(
                conversation_stream(client, cid, conversation_body(revision, message, target)).text
            )
            actual = events[-1][1]["turn"]["result"]
    assert events[-1][0] == "done"
    assert actual == expected


# D4：出境前置檢查在 200 之前；兩份快照


class SequenceControls:
    def __init__(self, *snapshots):
        self.snapshots = list(snapshots)
        self.taken = 0

    def snapshot(self):
        self.taken += 1
        return self.snapshots[min(self.taken, len(self.snapshots)) - 1]

    def load(self, folder):
        pass


def controls(web_search=True, **enabled):
    return Snapshot(True, web_search, MappingProxyType({p: enabled.get(p, True) for p in PROVIDERS}))


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize(
    ("fault", "status", "code"),
    [
        ("disabled", 409, "PROVIDER_DISABLED"),
        ("controls_unavailable", 503, "PROVIDER_CONTROLS_UNAVAILABLE"),
        ("no_key", 409, "KEY_NOT_CONFIGURED"),
        ("vault_down", 503, "VAULT_UNAVAILABLE"),
    ],
)
def test_stream_precheck_errors_are_json(stack, monkeypatch, endpoint, fault, status, code):
    from hybrid_gateway import egress

    app = stack.app()
    with stack.client(app) as client:
        if fault == "disabled":
            app.state.provider_controls = SequenceControls(controls(openai=False))
        elif fault == "controls_unavailable":
            app.state.provider_controls = SequenceControls(Snapshot(False, False))
        elif fault == "no_key":
            stack.vault.delete("openai")
        else:

            def broken(*args, **kwargs):
                raise RuntimeError("合成金鑰庫故障")

            monkeypatch.setattr(egress, "get_secret", broken)
        json_status = chat_json(client).status_code
        r, events, cid = run(client, endpoint)
        assert events is None and r.status_code == status == json_status
        assert r.json() == {"code": code}
        if cid:
            turn = last_turn(client, cid)
            assert turn["status"] == "failed" and turn["error_code"] == code
    assert stack.cloud_calls == []


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_disabled_between_precheck_and_run(stack, endpoint):
    app = stack.app()
    with stack.client(app) as client:
        cid, revision = new_conversation(client) if endpoint == "conversation" else (None, None)
        app.state.provider_controls = SequenceControls(FACTORY, controls(openai=False))
        if endpoint == "chat":
            r = chat_stream(client)
        else:
            r = conversation_stream(client, cid, conversation_body(revision))
        events = parse_events(r.text)
        assert events == [("error", {"code": "PROVIDER_DISABLED"})]
        if cid:
            assert last_turn(client, cid)["error_code"] == "PROVIDER_DISABLED"
    assert stack.cloud_calls == []


@pytest.mark.parametrize(("first", "second"), [(False, True), (True, False)])
def test_search_toggle_between_snapshots(stack, first, second):
    app = stack.app()
    with stack.client(app) as client:
        app.state.provider_controls = SequenceControls(
            controls(web_search=first), controls(web_search=second)
        )
        events = parse_events(chat_stream(client).text)
    assert events[-1][0] == "done"
    ((_, _, _, _, kwargs),) = stack.cloud_calls
    assert kwargs["web_search"] is first


# D4：本地中途失敗


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_local_midstream_failure(stack, endpoint):
    stack.state["local_chunks"] = ["本地", "第二段", "第三段", "第四段"]
    stack.state["local_fail_after"] = 2
    with stack.client() as client:
        r, events, cid = run(client, endpoint, SAFE, LOCAL)
        assert deltas(events) == "本地第二段"
        assert events[-1] == ("error", {"code": "LOCAL_UNAVAILABLE"})
        if cid:
            turn = last_turn(client, cid)
            contract("ConversationTurn", turn)
            assert turn["status"] == "failed" and turn["error_code"] == "LOCAL_UNAVAILABLE"
            assert turn["result"] is None


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_local_failure_before_any_delta_is_block(stack, endpoint):
    stack.state["local_fail_after"] = 0
    with stack.client() as client:
        r, events, cid = run(client, endpoint, SAFE, LOCAL)
    assert [name for name, _ in events] == ["done"]
    result = result_of(endpoint, events)
    assert (result["route"], result["reason_code"], result["answer"]) == ("BLOCK", "LOCAL_UNAVAILABLE", None)


# D6：未停止時不帶 stopped 鍵


def test_no_stopped_key_when_not_stopped(stack):
    with stack.client() as client:
        assert "stopped" not in chat_json(client).json()
        assert "stopped" not in parse_events(chat_stream(client).text)[-1][1]
        cid, revision = new_conversation(client)
        reply = conversation_json(client, cid, conversation_body(revision)).json()
        assert "stopped" not in reply["turn"]["result"]
        stored = client.get(f"/v1/conversations/{cid}", headers=ORIGIN).json()
        contract("Conversation", stored)
        assert all("stopped" not in (turn["result"] or {}) for turn in stored["turns"])


# D8：日誌


LOG_FIELD = re.compile(r"^[a-z_]+=[A-Za-z0-9_,:.\-]*$")


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("outcome", ["done", "error"])
def test_stream_logs_have_no_content(stack, caplog, endpoint, outcome):
    caplog.set_level(logging.DEBUG)
    marker_in, marker_out = "合成訊息標記甲乙丙", "合成回答標記丁戊己"
    stack.cloud_chunks = [marker_out[:3], marker_out[3:]]
    stack.cloud_error = outcome == "error"
    with stack.client() as client:
        r, events, _ = run(client, endpoint, f"{SAFE}{marker_in}")
    # 會話成功無結果行（D8），故以事件流到達終端事件防止空轉通過
    assert r.status_code == 200 and events and events[-1][0] == outcome
    text = caplog.text
    for secret in (marker_in, marker_out, marker_out[:3], marker_out[3:], EMAIL):
        assert secret not in text
    assert "sk-0000" not in text
    lines = [r.getMessage() for r in caplog.records if r.name.startswith("hybrid_gateway")]
    stream_lines = [line for line in lines if "stream=true" in line]
    if endpoint == "chat":
        assert stream_lines, lines
    for line in stream_lines:
        assert all(LOG_FIELD.match(field) for field in line.split(" ")), line
