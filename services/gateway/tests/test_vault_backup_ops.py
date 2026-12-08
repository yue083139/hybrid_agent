"""升版備份的本機指令：只刪備份格式檔名、移轉不搬備份並列出檔名（custom-instructions D4）。"""

import sqlite3
from contextlib import closing

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from hybrid_gateway import storage_ops
from hybrid_gateway.master_key import VaultUnavailable
from hybrid_gateway.storage_ops import delete_vault_backup, migrate_vault, vault_backups
from hybrid_gateway.vault import Vault

SECRET = "sk-" + "0" * 24


def upgraded_folder(tmp_path):
    key = Fernet.generate_key()
    path = tmp_path / "old" / "vault.db"
    Vault(path, key).put("openai", SecretStr(SECRET))
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("DROP TABLE custom_instructions")
        conn.execute("PRAGMA user_version = 1")
    Vault(path, key)
    return path, key


def test_vault_backups_lists_names_only(tmp_path):
    path, _ = upgraded_folder(tmp_path)
    names = vault_backups(path)
    assert len(names) == 1 and names[0].startswith("vault.db.pre-v2-") and "/" not in names[0]


@pytest.mark.parametrize(
    "name",
    [
        "vault.db",
        "../vault.db.pre-v2-20261209T000000Z",
        "vault.db.pre-v2-20261209T000000Z/../vault.db",
        "vault.db.pre-v2-2026",
        "VAULT.DB.PRE-V2-20261209T000000Z",
        "vault.db.pre-v2-20261209T000000Z.extra",
    ],
)
def test_delete_vault_backup_rejects_other_names(tmp_path, name):
    path, _ = upgraded_folder(tmp_path)
    before = sorted(p.name for p in path.parent.iterdir())
    with pytest.raises(ValueError):
        delete_vault_backup(path, name)
    assert sorted(p.name for p in path.parent.iterdir()) == before


def test_delete_vault_backup_removes_only_that_file(tmp_path):
    path, key = upgraded_folder(tmp_path)
    name = vault_backups(path)[0]
    delete_vault_backup(path, name)
    assert vault_backups(path) == [] and Vault(path, key).list()[0].configured
    with pytest.raises(ValueError):
        delete_vault_backup(path, name)


def test_migrate_vault_lists_backups(tmp_path):
    source, key = upgraded_folder(tmp_path)
    destination = tmp_path / "new" / "vault.db"
    found = migrate_vault(source, destination, key)
    assert found == vault_backups(source) and len(found) == 1
    assert vault_backups(destination) == []
    Vault.validate_existing(destination, key)


def test_cli_prints_backup_names_not_paths(tmp_path, monkeypatch, capsys):
    source, key = upgraded_folder(tmp_path)
    monkeypatch.setattr(storage_ops, "legacy_gateway_stopped", lambda port: None)
    monkeypatch.setattr(storage_ops, "acquire_master_key", lambda configured: key)
    assert storage_ops.main(["migrate-vault", "--source", str(source)]) == 0
    out = capsys.readouterr().out
    name = vault_backups(source)[0]
    assert name in out and str(tmp_path) not in out and "STORAGE_OPERATION_OK" in out


def test_cli_delete_backup(tmp_path, monkeypatch, capsys):
    path, _ = upgraded_folder(tmp_path)
    monkeypatch.setenv("HYBRID_VAULT_PATH", str(path))
    monkeypatch.setattr(storage_ops, "legacy_gateway_stopped", lambda port: None)
    name = vault_backups(path)[0]
    assert storage_ops.main(["delete-vault-backup", "--name", "vault.db"]) == 1
    assert vault_backups(path) == [name]
    assert storage_ops.main(["delete-vault-backup", "--name", name]) == 0
    assert vault_backups(path) == []
    assert str(tmp_path) not in capsys.readouterr().out


def test_migrate_refuses_bad_source_still(tmp_path):
    with pytest.raises(VaultUnavailable):
        migrate_vault(tmp_path / "missing.db", tmp_path / "new" / "vault.db", Fernet.generate_key())
