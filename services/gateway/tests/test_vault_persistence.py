"""耐久寫入與排他移轉使用合成資料。"""

import sqlite3
from contextlib import closing

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from hybrid_gateway.master_key import VaultUnavailable
from hybrid_gateway.storage_ops import migrate_vault
from hybrid_gateway.vault import Vault

SECRET = "sk-" + "0" * 24


def test_write_reopen_and_full_sync(tmp_path):
    key = Fernet.generate_key()
    path = tmp_path / "vault.db"
    vault = Vault(path, key)
    with closing(vault.connect()) as conn:
        assert conn.execute("PRAGMA synchronous").fetchone()[0] == 2
    vault.put("openai", SecretStr(SECRET))
    assert Vault(path, key).list()[0].configured
    Vault.validate_existing(path, key)
    assert SECRET.encode() not in path.read_bytes()


def test_wrong_key_rejects_existing_data(tmp_path):
    path = tmp_path / "vault.db"
    vault = Vault(path, Fernet.generate_key())
    vault.put("openai", SecretStr(SECRET))
    with pytest.raises(VaultUnavailable):
        Vault(path, Fernet.generate_key())


def test_migration_keeps_source_and_refuses_overwrite(tmp_path):
    master = Fernet.generate_key()
    source = tmp_path / "old/vault.db"
    vault = Vault(source, master)
    vault.put("openai", SecretStr(SECRET))
    before = source.read_bytes()
    destination = tmp_path / "new/vault.db"
    migrate_vault(source, destination, master)
    assert source.read_bytes() == before
    Vault.validate_existing(destination, master)
    with pytest.raises(VaultUnavailable):
        migrate_vault(source, destination, master)
    assert source.read_bytes() == before


def test_bad_source_does_not_publish(tmp_path):
    source = tmp_path / "bad.db"
    source.write_bytes(b"invalid synthetic sqlite")
    destination = tmp_path / "new/vault.db"
    with pytest.raises(VaultUnavailable):
        migrate_vault(source, destination, Fernet.generate_key())
    assert not destination.exists()


@pytest.mark.parametrize("failure", ["commit", "close"])
def test_write_failure_returns_fixed_503(tmp_path, monkeypatch, failure):
    import asyncio

    import httpx

    from hybrid_gateway.app import create_app
    from hybrid_gateway.config import Settings

    vault = Vault(tmp_path / "vault.db", Fernet.generate_key())
    original = vault.connect

    class BrokenConnection:
        def __init__(self):
            self.conn = original()

        def __enter__(self):
            return self

        def execute(self, *args):
            return self.conn.execute(*args)

        def __exit__(self, *args):
            if failure == "commit":
                self.conn.rollback()
                raise OSError("synthetic failure")
            return self.conn.__exit__(*args)

        def close(self):
            self.conn.close()
            if failure == "close":
                raise OSError("synthetic failure")

    monkeypatch.setattr(vault, "connect", BrokenConnection)
    app = create_app(settings=Settings(_env_file=None), vault=vault)

    async def request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000"
        ) as client:
            response = await client.put("/v1/keys/openai", json={"api_key": SECRET})
            assert response.status_code == 503
            assert response.json() == {"code": "VAULT_UNAVAILABLE"}
            assert SECRET not in response.text
            assert response.headers["cache-control"] == "no-store"
        await app.state.ollama.client.aclose()

    asyncio.run(request())


def test_interrupted_publish_keeps_source_and_blocks_destination(tmp_path, monkeypatch):
    from hybrid_gateway import storage_ops

    master = Fernet.generate_key()
    source = tmp_path / "old/vault.db"
    Vault(source, master).put("openai", SecretStr(SECRET))
    before = source.read_bytes()
    destination = tmp_path / "new/vault.db"
    monkeypatch.setattr(
        storage_ops.os, "link", lambda *args: (_ for _ in ()).throw(OSError("synthetic failure"))
    )
    with pytest.raises(VaultUnavailable):
        migrate_vault(source, destination, master)
    assert source.read_bytes() == before
    assert storage_ops.migration_marker(destination).exists()
    assert not destination.exists()


def test_unexpected_trigger_schema_refused(tmp_path):
    master = Fernet.generate_key()
    path = tmp_path / "vault.db"
    Vault(path, master)
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(
            "CREATE TRIGGER synthetic_trigger AFTER INSERT ON api_keys BEGIN DELETE FROM api_keys; END"
        )
    with pytest.raises(VaultUnavailable):
        Vault.validate_existing(path, master)


def test_extra_unique_index_rejected_before_migration(tmp_path):
    master = Fernet.generate_key()
    source = tmp_path / "source/vault.db"
    original = Vault(source, master)
    original.put("openai", SecretStr(SECRET))
    with closing(sqlite3.connect(source)) as conn, conn:
        conn.execute("CREATE UNIQUE INDEX extra_last4_unique ON api_keys(last4)")
    before = source.read_bytes()
    target = tmp_path / "destination/vault.db"
    with pytest.raises(VaultUnavailable):
        migrate_vault(source, target, master)
    assert not target.exists()
    assert source.read_bytes() == before


def test_valid_migration_preserves_two_providers_same_last4(tmp_path):
    master = Fernet.generate_key()
    source = tmp_path / "source/vault.db"
    Vault(source, master).put("openai", SecretStr(SECRET))
    target = tmp_path / "destination/vault.db"
    migrate_vault(source, target, master)
    result = Vault(target, master)
    result.put("gemini", SecretStr(SECRET))
    assert [row.provider for row in result.list() if row.configured] == ["openai", "gemini"]


def widen_file(path):
    import os
    import subprocess

    if os.name == "nt":
        script = "$a=Get-Acl -LiteralPath $env:PROBE_FILE; "
        script += "$sid=[Security.Principal.SecurityIdentifier]::new('S-1-1-0'); "
        script += "$r=[Security.AccessControl.FileSystemAccessRule]::new($sid,'FullControl','Allow'); "
        script += "$a.AddAccessRule($r); [IO.File]::SetAccessControl($env:PROBE_FILE,$a)"
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            env={**os.environ, "PROBE_FILE": str(path)},
            check=True,
            capture_output=True,
        )
    else:
        path.chmod(0o666)


def test_wide_file_rejects_reopen_and_deleted_key_replay(tmp_path):
    master = Fernet.generate_key()
    path = tmp_path / "private/vault.db"
    vault = Vault(path, master)
    vault.put("openai", SecretStr(SECRET))
    with closing(sqlite3.connect(path)) as conn:
        saved = conn.execute("SELECT * FROM api_keys").fetchone()
    vault.delete("openai")
    widen_file(path)
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("INSERT INTO api_keys VALUES (?,?,?,?)", saved)
    with pytest.raises(VaultUnavailable):
        Vault(path, master)
    with pytest.raises(VaultUnavailable):
        vault.list()
    with pytest.raises(VaultUnavailable):
        vault.put("gemini", SecretStr(SECRET))
