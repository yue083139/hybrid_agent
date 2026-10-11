"""只清理有受管 metadata 的過期備份；金鑰缺失不能重建。"""

import asyncio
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


@pytest.mark.parametrize("nonempty", [True, False])
def test_explicit_init_checks_store_first(monkeypatch, nonempty):
    stored = []

    class Backend:
        async def keys(self):
            return ["synthetic"] if nonempty else []

    class Keyring:
        def get_password(self, *args):
            return stored[0] if stored else None

        def set_password(self, service, name, value):
            stored.append(value)

    monkeypatch.setattr(history_key, "trusted_backend", lambda: Keyring())
    if nonempty:
        with pytest.raises(HistoryError):
            asyncio.run(history_key.initialize_history_key(Backend()))
        assert stored == []
    else:
        key = asyncio.run(history_key.initialize_history_key(Backend()))
        assert key == stored[0].encode() and len(stored) == 1
        assert asyncio.run(history_key.initialize_history_key(Backend())) == key and len(stored) == 1


def test_env_key_invalid_is_fixed():
    with pytest.raises(HistoryError, match="HISTORY_KEY_UNAVAILABLE"):
        history_key.acquire_history_key(SecretStr("invalid"))
    assert history_key.acquire_history_key(SecretStr(Fernet.generate_key().decode()))
