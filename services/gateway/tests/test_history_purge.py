"""history-data-controls D4–D6、D10、D11：刪除全部、AOF 重寫判定、金鑰與設定檔不受影響、稽核。"""

import asyncio
import hashlib
import logging
from uuid import uuid4

import pytest
from data_controls_helpers import (
    T0,
    Clock,
    app_client,
    at,
    chat_body,
    new_store,
    put,
    turn,
)

from hybrid_gateway import history_controls
from hybrid_gateway.conversation_models import ConversationChat
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.history_redis import RedisBackend

CONFIRM = {"confirmation": "DELETE_ALL_CONVERSATIONS"}


def run(coro):
    return asyncio.run(coro)


def digest_tree(root):
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


@pytest.mark.parametrize(
    "body",
    [{}, {"confirmation": "delete_all_conversations"}, {"confirmation": "刪除全部"}, {"confirmation": ""}],
)
def test_wrong_confirmation_deletes_nothing(tmp_path, monkeypatch, body):
    store, backend = new_store()
    put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    client, _ = app_client(store, tmp_path, monkeypatch)
    response = client.post("/v1/conversations/purge", json=body)
    assert response.status_code == 422
    assert response.json() == {"code": "HISTORY_CONFIRMATION_REQUIRED"}
    assert len(backend.values) == 1 and backend.compactions == 0


def test_purge_deletes_all_and_compacts(tmp_path, monkeypatch):
    store, backend = new_store()
    for n in range(3):
        put(store, backend, [turn("合成問題", at=at(T0))], created=T0, title=f"新對話 {n + 1}")
    run(store.set_retention(90, 0, acknowledge=True))
    setting = backend.setting
    client, _ = app_client(store, tmp_path, monkeypatch)
    response = client.post("/v1/conversations/purge", json=CONFIRM)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"deleted": 3, "compacted": True, "backups": "none"}
    assert backend.values == {} and backend.compactions == 1
    assert backend.setting == setting
    assert client.get("/v1/conversations").json() == {"conversations": []}


def test_purge_failure_is_all_or_nothing(tmp_path, monkeypatch):
    store, backend = new_store()
    put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    backend.fail_purge = True
    client, _ = app_client(store, tmp_path, monkeypatch)
    response = client.post("/v1/conversations/purge", json=CONFIRM)
    assert response.status_code == 503 and response.json() == {"code": "HISTORY_UNAVAILABLE"}
    assert len(backend.values) == 1


def test_compaction_failure_is_reported_not_rolled_back(tmp_path, monkeypatch):
    store, backend = new_store()
    put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    backend.compact_result = False
    client, _ = app_client(store, tmp_path, monkeypatch)
    assert client.post("/v1/conversations/purge", json=CONFIRM).json() == {
        "deleted": 1,
        "compacted": False,
        "backups": "none",
    }
    assert backend.values == {} and backend.dirty is True


def test_purge_during_started_request_does_not_revive():
    clock = Clock()
    store, backend = new_store(clock)
    c = put(store, backend, [], created=T0)
    body = ConversationChat.model_validate(chat_body(1))
    work = run(store.reserve(c.id, body))
    run(store.start(c.id, work.token))
    assert run(history_controls.purge_all(backend, None))["deleted"] == 1
    with pytest.raises(HistoryError, match="CONVERSATION_NOT_FOUND"):
        run(store.fail(c.id, work.token, "PROVIDER_ERROR"))
    with pytest.raises(HistoryError, match="CONVERSATION_NOT_FOUND"):
        run(store.get(c.id))
    assert backend.values == {}


@pytest.mark.parametrize("broken", ["settings", "backup_flag", "key"])
def test_purge_works_when_key_or_settings_broken(tmp_path, monkeypatch, broken):
    store, backend = new_store()
    put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    if broken == "settings":
        backend.setting = b"synthetic-not-ciphertext"
    client, _ = app_client(store, tmp_path, monkeypatch, history=broken != "key")
    if broken == "backup_flag":
        client.app.state.history_backup_error = True
    if broken == "key":
        client.app.state.storage_available = False
        assert client.get("/v1/conversations").status_code == 503
    response = client.post("/v1/conversations/purge", json=CONFIRM)
    assert response.status_code == 200, response.text
    assert response.json()["deleted"] == 1
    assert backend.values == {}


def test_purge_removes_managed_backups(tmp_path, monkeypatch):
    store, backend = new_store()
    client, _ = app_client(store, tmp_path, monkeypatch)
    backups = client.app.state.settings.storage_paths.backups
    for _ in range(2):
        folder = backups / f"backup-{uuid4()}"
        folder.mkdir(parents=True)
        (folder / "metadata.json").write_text("{}", encoding="utf-8")
    unrelated = backups / "keep-me.txt"
    unrelated.write_text("synthetic", encoding="utf-8")
    assert client.post("/v1/conversations/purge", json=CONFIRM).json()["backups"] == "ok"
    assert [p.name for p in backups.iterdir()] == ["keep-me.txt"]


def test_purge_backup_failure_is_reported(tmp_path, monkeypatch):
    store, backend = new_store()
    client, _ = app_client(store, tmp_path, monkeypatch)
    backups = client.app.state.settings.storage_paths.backups
    (backups / f"backup-{uuid4()}").mkdir(parents=True)

    def refuse(*args, **kwargs):
        raise OSError("synthetic")

    monkeypatch.setattr(history_controls.shutil, "rmtree", refuse)
    body = client.post("/v1/conversations/purge", json=CONFIRM).json()
    assert body["backups"] == "failed"


def test_purge_and_sweep_keep_vault_and_settings_dir(tmp_path, monkeypatch):
    clock = Clock()
    store, backend = new_store(clock)
    run(store.set_retention(30, 0, acknowledge=True))
    put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    client, _ = app_client(store, tmp_path, monkeypatch)
    data = client.app.state.settings.storage_paths
    data.settings.mkdir(parents=True, exist_ok=True)
    (data.settings / "provider-controls.json").write_text('{"disabled": ["gemini"]}', encoding="utf-8")
    (data.settings / "high-risk-action.json").write_text('{"high_risk_action": "LOCAL"}', encoding="utf-8")
    (data.settings / "synthetic-extra.bin").write_bytes(b"\0" * 16)
    vault_before = hashlib.sha256((tmp_path / "vault.db").read_bytes()).hexdigest()
    settings_before = digest_tree(data.settings)
    clock.advance(31)
    assert run(store.sweep()).deleted == 1
    put(store, backend, [turn("合成問題", at=at(clock()))], created=clock())
    assert client.post("/v1/conversations/purge", json=CONFIRM).json()["deleted"] == 1
    assert digest_tree(data.settings) == settings_before
    assert hashlib.sha256((tmp_path / "vault.db").read_bytes()).hexdigest() == vault_before
    assert client.get("/v1/conversations/retention").json()["retention_days"] == 30


def test_audit_logs_contain_counts_only(tmp_path, monkeypatch, caplog):
    clock = Clock()
    store, backend = new_store(clock)
    secret_title = "合成機密標題"
    c = put(store, backend, [turn("合成機密訊息", at=at(T0))], created=T0, title=secret_title)
    client, _ = app_client(store, tmp_path, monkeypatch)
    caplog.set_level(logging.INFO)
    client.put(
        "/v1/conversations/retention",
        json={"retention_days": 365, "expected_revision": 0, "acknowledge_deletion": True},
    )
    client.post("/v1/conversations/export", json={"mode": "original", "confirm_plaintext": True})
    clock.advance(400)
    run(store.sweep())
    put(store, backend, [turn("合成機密訊息", at=at(clock()))], created=clock(), title=secret_title)
    client.post("/v1/conversations/purge", json=CONFIRM)
    text = "\n".join(r.getMessage() for r in caplog.records if r.name == "hybrid_gateway.history")
    for action in ("action=retention_set", "action=export", "action=retention_sweep", "action=purge"):
        assert action in text
    assert secret_title not in caplog.text and "合成機密訊息" not in caplog.text and c.id not in caplog.text


class InfoConnection:
    """以腳本化 INFO persistence 回應檢驗重寫判定（D5），不連真 Redis。"""

    def __init__(self, states):
        self.states = list(states)
        self.commands = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def config_get(self, *args):
        return {
            "appendonly": "yes",
            "appendfsync": "always",
            "maxmemory-policy": "noeviction",
            "maxmemory": "268435456",
            "aof-load-truncated": "no",
        }

    async def info(self, section):
        if section == "server":
            return {"redis_version": "7.4.11"}
        state = self.states[0] if len(self.states) == 1 else self.states.pop(0)
        return {"aof_enabled": 1, "aof_last_write_status": "ok", **state}

    async def execute_command(self, *args):
        self.commands.append(args[0])
        return b"Background append only file rewriting started"


def backend_with(states, monkeypatch):
    backend = RedisBackend()
    # 第一筆給 check() 讀 aof_enabled／aof_last_write_status，之後才是 compact 的輪詢。
    connection = InfoConnection([CHECK, *states] if len(states) > 1 else states)
    monkeypatch.setattr(backend.client, "client", lambda: connection)
    monkeypatch.setattr("hybrid_gateway.history_redis.COMPACT_POLL", 0)
    return backend, connection


IDLE = {"aof_rewrite_in_progress": 0, "aof_rewrite_scheduled": 0, "aof_last_bgrewrite_status": "ok"}
CHECK = {**IDLE, "aof_rewrites": 0}


def test_compaction_requires_rewrite_counter_to_advance(monkeypatch):
    backend, connection = backend_with([{**IDLE, "aof_rewrites": 4}], monkeypatch)
    monkeypatch.setattr("hybrid_gateway.history_redis.COMPACT_TIMEOUT", 0.05)
    assert run(backend.compact()) is False
    assert connection.commands == ["BGREWRITEAOF"]


def test_compaction_waits_for_prior_rewrite_before_reading_counter(monkeypatch):
    states = [
        {**IDLE, "aof_rewrite_in_progress": 1, "aof_rewrites": 4},
        {**IDLE, "aof_rewrite_scheduled": 1, "aof_rewrites": 5},
        {**IDLE, "aof_rewrites": 5},
        {**IDLE, "aof_rewrite_in_progress": 1, "aof_rewrites": 5},
        {**IDLE, "aof_rewrites": 6},
    ]
    backend, connection = backend_with(states, monkeypatch)
    assert run(backend.compact()) is True
    assert connection.commands == ["BGREWRITEAOF"]


def test_compaction_counter_from_prior_rewrite_does_not_count(monkeypatch):
    # 刪除前已在跑的重寫完成後計數 +1，但其 fork 快照仍含舊密文；不得據此回報成功。
    states = [
        {**IDLE, "aof_rewrite_in_progress": 1, "aof_rewrites": 4},
        {**IDLE, "aof_rewrites": 5},
    ]
    backend, _ = backend_with(states, monkeypatch)
    monkeypatch.setattr("hybrid_gateway.history_redis.COMPACT_TIMEOUT", 0.05)
    assert run(backend.compact()) is False


def test_compaction_failed_status_is_false(monkeypatch):
    states = [{**IDLE, "aof_rewrites": 1}, {**IDLE, "aof_rewrites": 2, "aof_last_bgrewrite_status": "err"}]
    backend, _ = backend_with(states, monkeypatch)
    monkeypatch.setattr("hybrid_gateway.history_redis.COMPACT_TIMEOUT", 0.05)
    assert run(backend.compact()) is False


def test_compaction_is_serialized(monkeypatch):
    store, backend = new_store()
    order = []

    async def slow_compact():
        order.append("start")
        await asyncio.sleep(0.01)
        order.append("end")
        return True

    async def both():
        backend.compact = slow_compact
        await asyncio.gather(history_controls.compact(backend), history_controls.compact(backend))

    run(both())
    assert order == ["start", "end", "start", "end"]


def test_deletion_during_rewrite_keeps_dirty(monkeypatch):
    # D5：重寫 fork 之後才發生的刪除不在重寫結果內，完成時不得清掉 dirty。
    states = [
        {**IDLE, "aof_rewrites": 4},
        {**IDLE, "aof_rewrite_in_progress": 1, "aof_rewrites": 4},
        {**IDLE, "aof_rewrites": 5},
    ]
    backend, connection = backend_with(states, monkeypatch)

    async def evaluate(script, keys, args):
        return 1

    monkeypatch.setattr(backend, "evaluate", evaluate)
    info = connection.info

    async def info_with_delete(section):
        state = await info(section)
        if section == "persistence" and state.get("aof_rewrite_in_progress") == 1:
            assert await backend.sweep_delete("history:v1:conversation:x", "old", "setting")
        return state

    monkeypatch.setattr(connection, "info", info_with_delete)
    assert run(backend.compact()) is True
    assert backend.dirty is True
    # 對照：重寫期間無刪除時完成後清 dirty。
    states = [
        {**IDLE, "aof_rewrites": 4},
        {**IDLE, "aof_rewrite_in_progress": 1, "aof_rewrites": 4},
        {**IDLE, "aof_rewrites": 5},
    ]
    clean, _ = backend_with(states, monkeypatch)
    clean.dirty = True
    assert run(clean.compact()) is True
    assert clean.dirty is False
