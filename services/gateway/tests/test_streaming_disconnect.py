"""streaming-replies design D5、D6：真 uvicorn 下用戶端中斷連線即停止上游並保存已釋出部分。

作法同探針 P1；只連本機迴路，雲端與本地皆為替身。
"""

import socket
import threading
import time
from contextlib import contextmanager

import httpx
import pytest
import uvicorn
from streaming_helpers import (
    CLOUD,
    LOCAL,
    ORIGIN,
    SAFE,
    SECRET,
    StreamStack,
    contract,
    conversation_body,
)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def serve(app):
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{port}",
            trust_env=False,
            timeout=10,
            headers={**ORIGIN, "Host": "127.0.0.1:8000"},
        ) as client:
            yield client, app
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def read_deltas(response, count):
    seen, event = [], None
    for line in response.iter_lines():
        if line.startswith("event: "):
            event = line[7:]
        elif line.startswith("data: ") and event == "delta":
            seen.append(httpx.Response(200, content=line[6:]).json()["text"])
            if len(seen) == count:
                break
    return seen


def wait_turn(client, cid, predicate, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        turn = client.get(f"/v1/conversations/{cid}").json()["turns"][-1]
        if predicate(turn):
            return turn
        time.sleep(0.05)
    raise AssertionError(turn)


def conversation(client, target):
    cid = client.post("/v1/conversations", json={"target": target}).json()["id"]
    return cid, client.get(f"/v1/conversations/{cid}").json()["revision"]


@pytest.mark.parametrize("target", [CLOUD, LOCAL], ids=["cloud", "local"])
def test_disconnect_stops_upstream_and_saves(tmp_path, monkeypatch, target):
    stack = StreamStack(tmp_path, monkeypatch)
    stack.cloud_chunks = [f"第{i}段。" for i in range(100)]
    stack.cloud_delay = 0.05
    stack.state["local_chunks"] = [f"第{i}段。" for i in range(100)]
    stack.state["local_delay"] = 0.05
    with serve(stack.app()) as (client, app):
        cid, revision = conversation(client, target)
        with client.stream(
            "POST", f"/v1/conversations/{cid}/chat/stream", json=conversation_body(revision, SAFE, target)
        ) as r:
            assert r.status_code == 200
            shown = "".join(read_deltas(r, 3))
        turn = wait_turn(client, cid, lambda t: t["status"] != "pending")
        contract("ConversationTurn", turn)
        assert turn["status"] == "completed"
        result = turn["result"]
        assert result["stopped"] is True and result["sources"] == [] and result["thinking"] is None
        # 保存的是伺服器已釋出的部分：至少是用戶端已收到的，且遠少於全文
        assert result["answer"].startswith(shown) and len(result["answer"]) < len("".join(stack.cloud_chunks))
        progress = stack.cloud_progress if target is CLOUD else stack.state["local_sent"]
        time.sleep(0.5)
        later = stack.cloud_progress if target is CLOUD else stack.state["local_sent"]
        assert progress < 20 and later == progress, (progress, later)
        if target is CLOUD:
            assert stack.cloud_cancelled
        else:
            assert stack.state.get("local_closed")
        assert app.state.generations == set()


def test_stopped_answer_excludes_pending(tmp_path, monkeypatch):
    """最後一段以金鑰前綴結尾時停止：保存值不得含扣住的尾段（design D6）。"""
    stack = StreamStack(tmp_path, monkeypatch)
    stack.cloud_chunks = ["已顯示", "的部分 " + SECRET[:6]] + ["不會到"] * 50
    stack.cloud_delay = 0.05
    with serve(stack.app()) as (client, _):
        cid, revision = conversation(client, CLOUD)
        with client.stream(
            "POST", f"/v1/conversations/{cid}/chat/stream", json=conversation_body(revision)
        ) as r:
            read_deltas(r, 2)
        turn = wait_turn(client, cid, lambda t: t["status"] != "pending")
    assert turn["result"]["stopped"] is True
    assert turn["result"]["answer"] == "已顯示的部分 "


def test_stopped_turn_contract(tmp_path, monkeypatch):
    stack = StreamStack(tmp_path, monkeypatch)
    stack.cloud_chunks = ["一"] + ["二"] * 100
    stack.cloud_delay = 0.05
    with serve(stack.app()) as (client, _):
        cid, revision = conversation(client, CLOUD)
        with client.stream(
            "POST", f"/v1/conversations/{cid}/chat/stream", json=conversation_body(revision)
        ) as r:
            read_deltas(r, 1)
        wait_turn(client, cid, lambda t: t["status"] != "pending")
        stored = client.get(f"/v1/conversations/{cid}").json()
    contract("Conversation", stored)
    assert stored["turns"][-1]["result"]["stopped"] is True


def test_chat_stream_disconnect_stops_upstream(tmp_path, monkeypatch, caplog):
    import logging

    caplog.set_level(logging.INFO)
    stack = StreamStack(tmp_path, monkeypatch)
    stack.cloud_chunks = [f"第{i}段。" for i in range(100)]
    stack.cloud_delay = 0.05
    with serve(stack.app()) as (client, app):
        with client.stream("POST", "/v1/chat/stream", json={"message": SAFE, "target": CLOUD}) as r:
            read_deltas(r, 3)
        deadline = time.monotonic() + 5
        while app.state.generations and time.monotonic() < deadline:
            time.sleep(0.05)
        assert app.state.generations == set()
    assert stack.cloud_cancelled and stack.cloud_progress < 20
    assert any("stopped=true" in r.getMessage() for r in caplog.records)
