"""只清理有受管 metadata 的過期備份；金鑰缺失不能重建。"""

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from hybrid_gateway import history_key
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.history_ops import IMAGE, prune_backups


def backup(root, now, days):
    folder = root / ("backup-" + str(uuid4()))
    folder.mkdir()
    (folder / "metadata.json").write_text(
        json.dumps(
            {
                "version": 1,
                "image": IMAGE,
                "created_at": (now - timedelta(days=days)).isoformat(),
                "complete": True,
            }
        ),
        encoding="utf-8",
    )
    return folder


def test_only_owned_expired_backups_removed(tmp_path):
    now = datetime.now(UTC)
    old = backup(tmp_path, now, 8)
    recent = backup(tmp_path, now, 6)
    foreign = tmp_path / "other"
    foreign.mkdir()
    (foreign / "keep").write_text("synthetic")
    prune_backups(tmp_path, now=now)
    assert not old.exists() and recent.exists() and foreign.exists()


def test_unknown_metadata_blocks_cleanup(tmp_path):
    folder = tmp_path / ("backup-" + str(uuid4()))
    folder.mkdir()
    (folder / "metadata.json").write_text("{}")
    with pytest.raises(HistoryError):
        prune_backups(tmp_path)
    assert folder.exists()


def test_key_missing_never_calls_set_password(monkeypatch):
    class Backend:
        def get_password(self, *args):
            return None

        def set_password(self, *args):
            raise AssertionError("禁止自動建立")

    monkeypatch.setattr(history_key, "trusted_backend", lambda: Backend())
    with pytest.raises(HistoryError, match="HISTORY_KEY_UNAVAILABLE"):
        history_key.acquire_history_key()


def test_env_key_invalid_is_fixed():
    with pytest.raises(HistoryError, match="HISTORY_KEY_UNAVAILABLE"):
        history_key.acquire_history_key(SecretStr("invalid"))
    assert history_key.acquire_history_key(SecretStr(Fernet.generate_key().decode()))


def test_backup_metadata_failure_preserves_api_vault(tmp_path, monkeypatch):
    import httpx
    from fastapi.testclient import TestClient

    from hybrid_gateway import app as app_module
    from hybrid_gateway.config import Settings
    from hybrid_gateway.vault import Vault

    vault = Vault(tmp_path / "vault.db", Fernet.generate_key())
    vault.put("openai", SecretStr("sk-" + "0" * 24))
    monkeypatch.setattr(
        app_module,
        "prune_backups",
        lambda root: (_ for _ in ()).throw(HistoryError()),
    )
    app = app_module.create_app(
        settings=Settings(_env_file=None),
        vault=vault,
        ollama_transport=httpx.MockTransport(lambda request: httpx.Response(503)),
    )
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1)) as client:
        assert client.get("/v1/keys").status_code == 200
        assert client.get("/v1/conversations").json() == {"code": "HISTORY_UNAVAILABLE"}
