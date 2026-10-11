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
