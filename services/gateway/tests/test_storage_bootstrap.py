"""主密鑰初始化必須保留既有值並逐次驗回。"""

from unittest.mock import Mock

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from hybrid_gateway.master_key import VaultUnavailable, acquire_master_key
from hybrid_gateway.storage_lock import LifecycleLock
from hybrid_gateway.storage_ops import ensure_key


def fake_backend():
    values = {}
    backend = Mock()
    backend.get_password.side_effect = lambda service, name: values.get(name)
    backend.set_password.side_effect = lambda service, name, value: values.__setitem__(name, value)
    return backend, values


def test_missing_startup_key_never_creates():
    backend, _ = fake_backend()
    with pytest.raises(VaultUnavailable):
        acquire_master_key(None, get_backend=lambda: backend)
    backend.set_password.assert_not_called()


def test_create_readback_and_independent_domains():
    backend, values = fake_backend()
    api = ensure_key(backend, "master-key", has_data=False)
    history = ensure_key(backend, "history-master-key", has_data=False)
    assert api != history
    assert ensure_key(backend, "master-key", has_data=True) == api
    assert len(values) == 2
    assert backend.persist == 2


def test_existing_data_missing_key_never_creates():
    backend, _ = fake_backend()
    with pytest.raises(VaultUnavailable):
        ensure_key(backend, "master-key", has_data=True)
    backend.set_password.assert_not_called()


def test_readback_mismatch_fails_without_replacement():
    backend, values = fake_backend()
    backend.get_password.side_effect = [None, Fernet.generate_key().decode()]
    with pytest.raises(VaultUnavailable):
        ensure_key(backend, "master-key", has_data=False)
    assert len(values) == 1
    assert backend.set_password.call_count == 1


def test_environment_import_cannot_replace_existing():
    backend, values = fake_backend()
    values["master-key"] = Fernet.generate_key().decode()
    with pytest.raises(VaultUnavailable):
        ensure_key(backend, "master-key", has_data=False, secret=SecretStr(Fernet.generate_key().decode()))
    backend.set_password.assert_not_called()


def test_same_profile_lock_blocks_and_release_recovers(tmp_path):
    first = LifecycleLock(tmp_path / "profile")
    second = LifecycleLock(tmp_path / "profile")
    first.acquire()
    try:
        with pytest.raises(VaultUnavailable):
            second.acquire()
    finally:
        first.release()
    second.acquire()
    second.release()
    assert (tmp_path / "profile/locks/key-lifecycle.lock").exists()


def test_partial_initialization_preserves_first_key():
    backend, values = fake_backend()
    first = ensure_key(backend, "master-key", has_data=False)
    original = backend.set_password.side_effect
    backend.set_password.side_effect = OSError("synthetic failure")
    with pytest.raises(VaultUnavailable):
        ensure_key(backend, "history-master-key", has_data=False)
    assert values["master-key"].encode() == first
    backend.set_password.side_effect = original
    assert ensure_key(backend, "master-key", has_data=False) == first
    ensure_key(backend, "history-master-key", has_data=False)
    assert len(values) == 2


def test_invalid_environment_never_falls_back():
    backend, _ = fake_backend()
    with pytest.raises(VaultUnavailable):
        acquire_master_key(SecretStr("invalid"), get_backend=lambda: backend)
    backend.get_password.assert_not_called()


def test_initialized_data_validated_before_any_os_write(tmp_path, monkeypatch):
    import asyncio

    from history_helpers import MemoryBackend

    from hybrid_gateway import storage_ops
    from hybrid_gateway.config import Settings
    from hybrid_gateway.vault import Vault

    backend, values = fake_backend()
    values["master-key"] = Fernet.generate_key().decode()
    path = tmp_path / "data/vault.db"
    Vault(path, Fernet.generate_key()).put("openai", SecretStr("sk-" + "0" * 24))
    settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    monkeypatch.setattr(storage_ops, "legacy_gateway_stopped", lambda port: None)
    monkeypatch.setattr(storage_ops, "secure_directory", lambda path: path)
    with pytest.raises(VaultUnavailable):
        asyncio.run(storage_ops.initialize(settings, MemoryBackend(), backend))
    backend.set_password.assert_not_called()


def test_running_legacy_gateway_on_other_port_refused(monkeypatch):
    from hybrid_gateway import storage_ops

    monkeypatch.setattr(
        storage_ops.socket, "create_connection", lambda *args, **kwargs: (_ for _ in ()).throw(OSError())
    )
    monkeypatch.setattr(storage_ops.subprocess, "run", lambda *args, **kwargs: Mock(returncode=2))
    if storage_ops.os.name == "nt":
        with pytest.raises(VaultUnavailable):
            storage_ops.legacy_gateway_stopped(18423)


def test_gateway_holds_shared_lock_and_missing_vault_never_created(tmp_path, monkeypatch):
    import httpx
    from fastapi.testclient import TestClient

    from hybrid_gateway.app import create_app
    from hybrid_gateway.config import Settings

    settings = Settings(
        _env_file=None, data_dir=tmp_path / "data", master_key=SecretStr(Fernet.generate_key().decode())
    )
    transport = httpx.MockTransport(lambda request: httpx.Response(503))
    first = create_app(settings=settings, ollama_transport=transport)
    second = create_app(
        settings=Settings(_env_file=None, data_dir=tmp_path / "other"), ollama_transport=transport
    )
    with TestClient(first, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1)) as client:
        assert client.get("/v1/keys").status_code == 503
        assert not settings.vault_path.exists()
        with TestClient(second, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1)) as contender:
            assert contender.get("/healthz").status_code == 200
            assert contender.get("/v1/keys").status_code == 503
            assert contender.get("/v1/conversations").json() == {"code": "HISTORY_KEY_UNAVAILABLE"}


def test_empty_existing_schema_can_initialize_without_replacing_data(tmp_path, monkeypatch):
    import asyncio

    from history_helpers import MemoryBackend

    from hybrid_gateway import storage_ops
    from hybrid_gateway.config import Settings
    from hybrid_gateway.vault import Vault

    backend, values = fake_backend()
    path = tmp_path / "data/vault.db"
    Vault(path, Fernet.generate_key())
    (tmp_path / "data/history-backups").mkdir()
    settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    monkeypatch.setattr(storage_ops, "legacy_gateway_stopped", lambda port: None)
    monkeypatch.setattr(storage_ops, "secure_directory", lambda path: path)
    asyncio.run(storage_ops.initialize(settings, MemoryBackend(), backend))
    assert set(values) == {"master-key", "history-master-key"}
    Vault.validate_existing(path, values["master-key"].encode())


def test_backup_without_history_key_blocks_all_key_writes(tmp_path, monkeypatch):
    import asyncio

    from history_helpers import MemoryBackend

    from hybrid_gateway import storage_ops
    from hybrid_gateway.config import Settings

    backend, values = fake_backend()
    settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    backup = settings.history_backups_path
    backup.mkdir(parents=True)
    (backup / "synthetic-backup").write_bytes(b"synthetic ciphertext")
    monkeypatch.setattr(storage_ops, "legacy_gateway_stopped", lambda port: None)
    monkeypatch.setattr(storage_ops, "secure_directory", lambda path: path)
    with pytest.raises(VaultUnavailable):
        asyncio.run(storage_ops.initialize(settings, MemoryBackend(), backend))
    backend.set_password.assert_not_called()
    assert values == {}


def _lost_key_setup(tmp_path, monkeypatch, *, key_present):
    import asyncio
    import base64

    from history_helpers import MemoryBackend

    from hybrid_gateway import storage_ops
    from hybrid_gateway.config import Settings
    from hybrid_gateway.history import ConversationStore
    from hybrid_gateway.models import Target

    backend, values = fake_backend()
    old_key = base64.urlsafe_b64encode(b"\2" * 32).decode()
    if key_present:
        values["history-master-key"] = old_key
    history = MemoryBackend()
    old = ConversationStore(history, old_key.encode())
    asyncio.run(old.set_retention(30, 0, acknowledge=True))
    asyncio.run(old.create(Target(provider="openai", model="synthetic")))
    settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    monkeypatch.setattr(storage_ops, "legacy_gateway_stopped", lambda port: None)
    monkeypatch.setattr(storage_ops, "secure_directory", lambda path: path)
    # 同 test_empty_existing_schema_can_initialize_without_replacing_data：先建空金鑰庫（由它建安全目錄）。
    from hybrid_gateway.vault import Vault

    Vault(settings.vault_path, Fernet.generate_key())
    settings.history_backups_path.mkdir(parents=True)
    return asyncio, storage_ops, settings, history, backend, values


def test_lost_key_purge_then_init_resets_retention(tmp_path, monkeypatch, capsys):
    from hybrid_gateway import history_controls
    from hybrid_gateway.history import ConversationStore

    asyncio, storage_ops, settings, history, backend, values = _lost_key_setup(
        tmp_path, monkeypatch, key_present=False
    )
    # 金鑰遺失時有會話鍵仍須拒絕，不動設定鍵。
    stale = history.setting
    with pytest.raises(VaultUnavailable):
        asyncio.run(storage_ops.initialize(settings, history, backend))
    assert history.setting == stale
    asyncio.run(history_controls.purge_all(history, settings.history_backups_path))
    outcome = asyncio.run(storage_ops.initialize(settings, history, backend))
    assert outcome.retention_reset is True
    assert history.setting is None
    store = ConversationStore(history, values["history-master-key"].encode())
    state = asyncio.run(store.retention())
    assert state.days is None
    asyncio.run(store.set_retention(90, state.revision, acknowledge=True))
    from hybrid_gateway.models import Target

    created = asyncio.run(store.create(Target(provider="openai", model="synthetic")))
    assert asyncio.run(store.get(created.id)).id == created.id
    monkeypatch.setattr(storage_ops, "initialize", lambda *a, **k: _async_value(outcome))
    monkeypatch.setattr(storage_ops, "get_settings", lambda: settings)
    assert storage_ops.main(["init"]) == 0
    assert capsys.readouterr().out.splitlines() == ["HISTORY_RETENTION_RESET", "STORAGE_OPERATION_OK"]


async def _async_value(value):
    return value


def test_init_keeps_settings_when_key_present(tmp_path, monkeypatch):
    from hybrid_gateway import history_controls
    from hybrid_gateway.history import ConversationStore

    asyncio, storage_ops, settings, history, backend, values = _lost_key_setup(
        tmp_path, monkeypatch, key_present=True
    )
    before = history.setting
    asyncio.run(history_controls.purge_all(history, settings.history_backups_path))
    outcome = asyncio.run(storage_ops.initialize(settings, history, backend))
    assert outcome.retention_reset is False
    assert history.setting == before
    store = ConversationStore(history, values["history-master-key"].encode())
    assert asyncio.run(store.retention()).days == 30


def test_init_keeps_settings_when_backup_remains(tmp_path, monkeypatch):
    from hybrid_gateway import history_controls

    asyncio, storage_ops, settings, history, backend, values = _lost_key_setup(
        tmp_path, monkeypatch, key_present=False
    )
    asyncio.run(history_controls.purge_all(history, None))
    (settings.history_backups_path / "synthetic-backup").write_bytes(b"synthetic ciphertext")
    before = history.setting
    with pytest.raises(VaultUnavailable):
        asyncio.run(storage_ops.initialize(settings, history, backend))
    assert history.setting == before


def test_reset_failure_then_rerun_init_recovers(tmp_path, monkeypatch):
    # 架構 P1：重置 CAS 失敗時新金鑰不得已先寫入，否則重跑 init 不再符合重置條件而永久 503。
    from hybrid_gateway import history_controls
    from hybrid_gateway.history import ConversationStore
    from hybrid_gateway.history_errors import HistoryError

    asyncio, storage_ops, settings, history, backend, values = _lost_key_setup(
        tmp_path, monkeypatch, key_present=False
    )
    asyncio.run(history_controls.purge_all(history, settings.history_backups_path))
    write_setting = history.write_setting

    async def flaky(value, expected):
        raise HistoryError("HISTORY_UNAVAILABLE")

    monkeypatch.setattr(history, "write_setting", flaky)
    with pytest.raises(VaultUnavailable):
        asyncio.run(storage_ops.initialize(settings, history, backend))
    monkeypatch.setattr(history, "write_setting", write_setting)
    outcome = asyncio.run(storage_ops.initialize(settings, history, backend))
    assert outcome.retention_reset is True
    store = ConversationStore(history, values["history-master-key"].encode())
    assert asyncio.run(store.retention()).days is None


def test_init_keeps_corrupt_settings_when_key_present(tmp_path, monkeypatch):
    # 紅隊 P4：金鑰仍在而設定鍵毀損時不重置（保持 503 由使用者處理），不得把毀損當遺失。
    from hybrid_gateway import history_controls

    asyncio, storage_ops, settings, history, backend, values = _lost_key_setup(
        tmp_path, monkeypatch, key_present=True
    )
    asyncio.run(history_controls.purge_all(history, settings.history_backups_path))
    history.setting = "corrupt-synthetic-ciphertext"
    outcome = asyncio.run(storage_ops.initialize(settings, history, backend))
    assert outcome.retention_reset is False
    assert history.setting == "corrupt-synthetic-ciphertext"
