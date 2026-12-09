"""history-data-controls 實作輪紅隊 P4：單元層補負例（每條配變異實錄）。"""

import asyncio
import pathlib
from uuid import uuid4

import keyring
from data_controls_helpers import (
    PHONE,
    T0,
    Clock,
    Mark,
    app_client,
    at,
    new_store,
    put,
    turn,
)
from keyring.backend import KeyringBackend

from hybrid_gateway import history_controls, history_export
from hybrid_gateway.history_controls import Sweeper

CONFIRM = {"confirmation": "DELETE_ALL_CONVERSATIONS"}


def run(coro):
    return asyncio.run(coro)


def test_startup_forces_compaction_without_deletions(tmp_path, monkeypatch):
    # D5：啟動清掃即使無到期會話也強制重寫一次，清掉上次執行遺留在 AOF 的舊密文。
    store, backend = new_store()
    client, _ = app_client(store, tmp_path, monkeypatch)
    with client:
        for _ in range(200):
            state = client.get("/v1/conversations/retention").json()["last_sweep"]
            if state["status"] != "never":
                break
            run(asyncio.sleep(0.01))
    assert state["deleted"] == 0 and state["compacted"] is True
    assert backend.compactions >= 1


def test_sweep_with_deletions_but_failed_rewrite_is_failed():
    clock = Clock()
    store, backend = new_store(clock)
    run(store.set_retention(30, 0, acknowledge=True))
    put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    clock.advance(31)
    backend.compact_result = False
    state = run(Sweeper().run(lambda: store))
    assert state.deleted == 1 and state.compacted is False
    assert state.status == "failed"


def _backup(root):
    folder = root / f"backup-{uuid4()}"
    folder.mkdir(parents=True)
    (folder / "metadata.json").write_text("{}", encoding="utf-8")
    return folder


def _fake_symlink(monkeypatch, predicate):
    # Windows 一般帳戶無建立連結權限：以替換 is_symlink 模擬，檢驗兩道連結檢查各自擋下。
    original = pathlib.Path.is_symlink
    monkeypatch.setattr(pathlib.Path, "is_symlink", lambda self: predicate(self) or original(self))


def test_backup_entry_symlink_refused(tmp_path, monkeypatch):
    folder = _backup(tmp_path / "backups")
    _fake_symlink(monkeypatch, lambda p: p == folder)
    assert history_controls.remove_backups(tmp_path / "backups") == "failed"
    assert (folder / "metadata.json").exists()


def test_symlink_inside_backup_refused(tmp_path, monkeypatch):
    folder = _backup(tmp_path / "backups")
    inner = folder / "metadata.json"
    _fake_symlink(monkeypatch, lambda p: p == inner)
    assert history_controls.remove_backups(tmp_path / "backups") == "failed"
    assert inner.exists()


def test_invalid_range_withholds_whole_conversation():
    # 存檔範圍正常由模型驗證擋下；匯出仍須防禦已落盤的不合法範圍（舊版或毀損），整會話扣留。
    store, backend = new_store()
    c = put(store, backend, [turn("合成一般問題", at=at(T0)), turn("短訊息", at=at(T0 + 1))], created=T0)
    c.turns[1].marks = [Mark.model_construct(start=0, end=99, action="MASK")]
    rows = history_export.masked_conversation(c)["turns"]
    assert [r["withheld"] for r in rows] == [True, True]
    assert all(r["message"] is None for r in rows)


def test_mask_replaces_longer_text_first():
    short = PHONE[:4]
    masked = history_export.mask("電話 " + PHONE, {short: "片段", PHONE: "MOBILE_PHONE"})
    assert masked == "電話 〔遮罩:MOBILE_PHONE〕"
    assert PHONE[4:] not in masked


class RecordingKeyring(KeyringBackend):
    priority = 1

    def __init__(self, entries):
        super().__init__()
        self.entries = dict(entries)
        self.writes = []

    def get_password(self, service, username):
        return self.entries.get((service, username))

    def set_password(self, service, username, password):
        self.writes.append(("set", username))
        self.entries[(service, username)] = password

    def delete_password(self, service, username):
        self.writes.append(("delete", username))
        self.entries.pop((service, username))


def test_purge_and_sweep_keep_both_keyring_entries(tmp_path, monkeypatch):
    # design D6：假金鑰環兩個條目（master-key、history-master-key）在刪除全部與清掃後不變。
    entries = {
        ("hybrid_agent", "master-key"): "synthetic-master-" + "0" * 16,
        ("hybrid_agent", "history-master-key"): "synthetic-history-" + "0" * 16,
    }
    fake = RecordingKeyring(entries)
    monkeypatch.setattr(keyring, "get_keyring", lambda: fake)
    monkeypatch.setattr(keyring.core, "_keyring_backend", fake)
    clock = Clock()
    store, backend = new_store(clock)
    run(store.set_retention(30, 0, acknowledge=True))
    put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    client, _ = app_client(store, tmp_path, monkeypatch)
    clock.advance(31)
    assert run(Sweeper().run(lambda: store)).deleted == 1
    put(store, backend, [turn("合成問題", at=at(clock()))], created=clock())
    assert client.post("/v1/conversations/purge", json=CONFIRM).json()["deleted"] == 1
    assert fake.entries == entries
    assert fake.writes == []
