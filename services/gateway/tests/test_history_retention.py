"""history-data-controls D1–D3：保留期限、到期判準、邏輯隱藏與清掃（只用合成資料與記憶體後端）。"""

import asyncio
import time

import pytest
from data_controls_helpers import (
    CLOUD,
    DAY,
    T0,
    Clock,
    app_client,
    at,
    chat_body,
    new_store,
    put,
    turn,
)

from hybrid_gateway.history import Reservation
from hybrid_gateway.history_errors import HistoryError


def run(coro):
    return asyncio.run(coro)


def put_retention(client, days, revision, **extra):
    return client.put(
        "/v1/conversations/retention",
        json={"retention_days": days, "expected_revision": revision, **extra},
    )


def test_default_is_unlimited_and_options_validated(tmp_path, monkeypatch):
    store, _ = new_store()
    client, _ = app_client(store, tmp_path, monkeypatch)
    body = client.get("/v1/conversations/retention").json()
    assert body["retention_days"] is None and body["revision"] == 0
    assert body["last_sweep"]["status"] in {"never", "ok"}
    for bad in (0, 7, 31, "30", 3650):
        response = put_retention(client, bad, 0, acknowledge_deletion=True)
        assert response.status_code == 422
    assert put_retention(client, 90, 0, acknowledge_deletion=True).status_code == 200


def test_shortening_requires_acknowledgement(tmp_path, monkeypatch):
    store, _ = new_store()
    client, _ = app_client(store, tmp_path, monkeypatch)
    refused = put_retention(client, 365, 0)
    assert refused.status_code == 422
    assert refused.json() == {"code": "HISTORY_CONFIRMATION_REQUIRED"}
    assert client.get("/v1/conversations/retention").json()["retention_days"] is None
    ok = put_retention(client, 365, 0, acknowledge_deletion=True).json()
    assert ok["retention_days"] == 365 and ok["revision"] == 1
    # 放寬或改回不限不需確認
    assert put_retention(client, None, 1).status_code == 200
    assert put_retention(client, 30, 2).status_code == 422
    assert put_retention(client, 30, 2, acknowledge_deletion=True).status_code == 200
    assert put_retention(client, 90, 3).status_code == 200


def test_put_requires_current_revision(tmp_path, monkeypatch):
    store, _ = new_store()
    client, _ = app_client(store, tmp_path, monkeypatch)
    assert put_retention(client, 90, 5, acknowledge_deletion=True).json() == {"code": "REVISION_CONFLICT"}


def test_setting_is_encrypted_at_rest():
    store, backend = new_store()
    run(store.set_retention(30, 0, acknowledge=True))
    assert backend.setting is not None and b"retention" not in backend.setting


def test_corrupt_settings_fail_closed(tmp_path, monkeypatch):
    store, backend = new_store()
    c = put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    backend.setting = b"synthetic-not-ciphertext"
    client, calls = app_client(store, tmp_path, monkeypatch)
    for response in (
        client.get("/v1/conversations"),
        client.get(f"/v1/conversations/{c.id}"),
        client.post(f"/v1/conversations/{c.id}/chat", json=chat_body(1)),
        client.get("/v1/conversations/retention"),
        client.post("/v1/conversations/export", json={"mode": "masked"}),
    ):
        assert response.status_code == 503
        assert response.json() == {"code": "HISTORY_CORRUPT"}
    assert calls == []


def test_rename_and_reads_do_not_extend_retention():
    clock = Clock()
    store, backend = new_store(clock)
    run(store.set_retention(30, 0, acknowledge=True))
    c = put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    clock.advance(20)
    renamed = run(store.update(c.id, 1, title="合成改名"))
    assert renamed.updated_at > c.updated_at
    clock.advance(11)
    with pytest.raises(HistoryError, match="CONVERSATION_NOT_FOUND"):
        run(store.get(c.id))


def test_unlimited_never_expires():
    clock = Clock()
    store, backend = new_store(clock)
    c = put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    clock.advance(3650)
    assert run(store.get(c.id)).id == c.id


def test_sweep_failure_still_hides_expired(tmp_path, monkeypatch):
    clock = Clock()
    store, backend = new_store(clock)
    run(store.set_retention(30, 0, acknowledge=True))
    old = put(store, backend, [turn("合成過期問題", at=at(T0))], created=T0, title="新對話 1")
    fresh = put(
        store, backend, [turn("合成新問題", at=at(T0 + 25 * DAY))], created=T0 + 25 * DAY, title="新對話 2"
    )
    clock.advance(31)
    backend.fail_sweep_delete = True
    client, calls = app_client(store, tmp_path, monkeypatch)
    result = run(store.sweep())
    assert result.failed and result.deleted == 0
    assert store.key(old.id) in backend.values  # 物理刪除失敗
    assert [c["id"] for c in client.get("/v1/conversations").json()["conversations"]] == [fresh.id]
    assert client.get(f"/v1/conversations/{old.id}").json() == {"code": "CONVERSATION_NOT_FOUND"}
    assert client.post(f"/v1/conversations/{old.id}/chat", json=chat_body(1)).status_code == 404
    assert (
        client.patch(f"/v1/conversations/{old.id}", json={"expected_revision": 1, "title": "x"}).status_code
        == 404
    )
    exported = client.post("/v1/conversations/export", json={"mode": "original", "confirm_plaintext": True})
    assert [c["id"] for c in exported.json()["conversations"]] == [fresh.id]
    assert calls == []


def test_sweep_deletes_expired_and_reports(tmp_path, monkeypatch):
    clock = Clock()
    store, backend = new_store(clock)
    run(store.set_retention(30, 0, acknowledge=True))
    put(store, backend, [turn("合成過期問題", at=at(T0))], created=T0)
    put(store, backend, [], created=T0 + 10 * DAY, title="新對話 2")
    keep = put(
        store, backend, [turn("合成新問題", at=at(T0 + 29 * DAY))], created=T0 + 29 * DAY, title="新對話 3"
    )
    clock.advance(41)
    result = run(store.sweep())
    assert (result.deleted, result.failed) == (2, False)
    assert list(backend.values) == [store.key(keep.id)]


def test_pending_with_valid_lease_is_not_expired():
    clock = Clock()
    store, backend = new_store(clock)
    run(store.set_retention(30, 0, acknowledge=True))
    pending = turn("合成處理中", at=at(T0 + 29 * DAY), status="pending")
    c = put(
        store,
        backend,
        [turn("合成舊問題", at=at(T0)), pending],
        created=T0,
        reservation=Reservation(
            request_id=pending.request_id, token="t", phase="started", lease=T0 + 31 * DAY
        ),
    )
    clock.advance(30.5)
    assert run(store.get(c.id)).id == c.id
    assert run(store.sweep()).deleted == 0


def test_expired_reserved_lease_is_swept():
    clock = Clock()
    store, backend = new_store(clock)
    run(store.set_retention(30, 0, acknowledge=True))
    pending = turn("合成處理中", at=at(T0 + 29 * DAY), status="pending")
    c = put(
        store,
        backend,
        [turn("合成舊問題", at=at(T0)), pending],
        created=T0,
        reservation=Reservation(
            request_id=pending.request_id, token="t", phase="reserved", lease=T0 + 29 * DAY + 300
        ),
    )
    clock.advance(31)
    assert run(store.sweep()).deleted == 1
    assert store.key(c.id) not in backend.values


def test_sweep_uses_settings_snapshot():
    clock = Clock()
    store, backend = new_store(clock)
    run(store.set_retention(30, 0, acknowledge=True))
    c = put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    clock.advance(31)

    async def relax():
        await store.set_retention(None, 1, acknowledge=False)

    backend.before_sweep_delete = relax
    result = run(store.sweep())
    assert result.deleted == 0
    assert store.key(c.id) in backend.values
    assert run(store.get(c.id)).id == c.id


def test_sweep_compacts_after_any_deletion(tmp_path, monkeypatch):
    clock = Clock()
    store, backend = new_store(clock)
    run(store.set_retention(30, 0, acknowledge=True))
    put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    clock.advance(31)
    client, _ = app_client(store, tmp_path, monkeypatch)
    with client:
        for _ in range(200):
            state = client.get("/v1/conversations/retention").json()["last_sweep"]
            if state["status"] != "never":
                break
            time.sleep(0.01)
    assert state["status"] == "ok" and state["deleted"] == 1 and state["compacted"] is True
    assert backend.compactions >= 1 and backend.values == {}


def test_put_retention_triggers_sweep(tmp_path, monkeypatch):
    clock = Clock()
    store, backend = new_store(clock)
    put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    clock.advance(40)
    client, _ = app_client(store, tmp_path, monkeypatch)
    body = put_retention(client, 30, 0, acknowledge_deletion=True).json()
    assert body["last_sweep"]["deleted"] == 1
    assert backend.values == {}


def test_target_change_and_chat_in_unexpired_conversation_still_work(tmp_path, monkeypatch):
    clock = Clock()
    store, backend = new_store(clock)
    run(store.set_retention(30, 0, acknowledge=True))
    c = put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    clock.advance(10)
    client, calls = app_client(store, tmp_path, monkeypatch)
    response = client.post(f"/v1/conversations/{c.id}/chat", json=chat_body(1))
    assert response.status_code == 200
    assert len(calls) == 1
    assert response.json()["turn"]["target"] == CLOUD.model_dump()


@pytest.mark.parametrize("value", ["yes", 1, "1", "on", "true"])
def test_acknowledgement_must_be_json_true(tmp_path, monkeypatch, value):
    # 契約 const true：寬鬆布林（"yes"、1、"on"）不得當成確認，回固定碼且零副作用。
    store, backend = new_store()
    client, _ = app_client(store, tmp_path, monkeypatch)
    refused = put_retention(client, 30, 0, acknowledge_deletion=value)
    assert refused.status_code == 422
    assert refused.json() == {"code": "HISTORY_CONFIRMATION_REQUIRED"}
    assert backend.setting is None
