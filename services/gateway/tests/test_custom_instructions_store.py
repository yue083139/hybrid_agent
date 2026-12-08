"""自訂指示的加密保存、金鑰庫版本 2 升版與升版備份（custom-instructions D4、D10）；只用合成文字。"""

import logging
import re
import sqlite3
from contextlib import closing

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr

from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.master_key import VaultUnavailable
from hybrid_gateway.storage_ops import vault_has_data
from hybrid_gateway.vault import Vault

SECRET = "sk-" + "0" * 24
ORIGIN = {"Origin": "http://127.0.0.1:8000"}
TEXT = "合成指示：回答一律使用繁體中文，語氣簡潔。"
BACKUP = re.compile(r"^vault\.db\.pre-v2-[0-9]{8}T[0-9]{6}Z$")


@pytest.fixture
def key():
    return Fernet.generate_key()


@pytest.fixture
def vault(tmp_path, key):
    return Vault(tmp_path / "vault.db", key)


def tables(path):
    with closing(sqlite3.connect(path)) as conn:
        names = [
            r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        ]
        return names, conn.execute("PRAGMA user_version").fetchone()[0]


def backups(folder):
    return sorted(p.name for p in folder.iterdir() if p.name.startswith("vault.db.pre-v2"))


def downgrade_to_v1(path):
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("DROP TABLE custom_instructions")
        conn.execute("PRAGMA user_version = 1")


# ── 金鑰庫層 ──


def test_new_vault_is_v2_without_backup(vault, tmp_path):
    assert tables(vault.path) == (["api_keys", "custom_instructions", "exposure_rules"], 2)
    assert backups(tmp_path) == []


def test_instructions_encrypted_at_rest(vault):
    record = vault.put_instructions(TEXT, True)
    assert record.text == TEXT and record.enabled is True
    assert TEXT.encode("utf-8") not in vault.path.read_bytes()
    assert vault.get_instructions().text == TEXT
    vault.delete_instructions()
    assert vault.get_instructions() is None
    vault.delete_instructions()


def test_has_data_counts_instructions(vault):
    assert vault_has_data(vault.path) is False
    vault.put_instructions(TEXT, False)
    assert vault_has_data(vault.path) is True


def test_vault_v1_upgrades_to_v2_keys_still_decrypt(tmp_path, key, caplog):
    path = tmp_path / "vault.db"
    old = Vault(path, key)
    old.put("openai", SecretStr(SECRET))
    old.add_rule("deny", "鳳凰計畫")
    downgrade_to_v1(path)
    assert tables(path) == (["api_keys", "exposure_rules"], 1)
    caplog.set_level(logging.INFO)
    upgraded = Vault(path, key)
    assert tables(path) == (["api_keys", "custom_instructions", "exposure_rules"], 2)
    assert upgraded.list()[0].configured and [r.text for r in upgraded.list_rules()] == ["鳳凰計畫"]
    names = backups(tmp_path)
    assert len(names) == 1 and BACKUP.match(names[0])
    # 備份是升版前的版本 1 快照，可被舊版驗證接受
    assert tables(tmp_path / names[0]) == (["api_keys", "exposure_rules"], 1)
    Vault.validate_existing(tmp_path / names[0], key)
    notices = [r.getMessage() for r in caplog.records if "vault upgraded to v2" in r.getMessage()]
    assert len(notices) == 1
    fixed = "vault upgraded to v2; old-version backup retained, delete after verification: backup="
    assert notices[0] == fixed + str(tmp_path / names[0])


def test_v0_vault_also_upgrades_with_backup(tmp_path, key):
    path = tmp_path / "vault.db"
    Vault(path, key).put("openai", SecretStr(SECRET))
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("DROP TABLE custom_instructions")
        conn.execute("DROP TABLE exposure_rules")
        conn.execute("PRAGMA user_version = 0")
    upgraded = Vault(path, key)
    assert tables(path)[1] == 2 and upgraded.list()[0].configured
    assert len(backups(tmp_path)) == 1


def test_upgrade_never_reuses_stale_backup(tmp_path, key):
    path = tmp_path / "vault.db"
    Vault(path, key).put("openai", SecretStr(SECRET))
    downgrade_to_v1(path)
    stale = tmp_path / "vault.db.pre-v2-20200101T000000Z"
    stale.write_bytes(b"synthetic-stale")
    Vault(path, key)
    names = backups(tmp_path)
    assert len(names) == 2 and stale.read_bytes() == b"synthetic-stale"


def test_reopen_v2_makes_no_new_backup(tmp_path, key):
    path = tmp_path / "vault.db"
    Vault(path, key).put("openai", SecretStr(SECRET))
    downgrade_to_v1(path)
    Vault(path, key)
    Vault(path, key)
    assert len(backups(tmp_path)) == 1


def test_backup_failure_blocks_upgrade(tmp_path, key, monkeypatch):
    from hybrid_gateway import vault as vault_module

    path = tmp_path / "vault.db"
    Vault(path, key).put("openai", SecretStr(SECRET))
    downgrade_to_v1(path)

    def broken(*args, **kwargs):
        raise OSError("合成備份失敗")

    monkeypatch.setattr(vault_module, "backup_before_upgrade", broken)
    with pytest.raises(VaultUnavailable):
        Vault(path, key)
    assert tables(path) == (["api_keys", "exposure_rules"], 1)


@pytest.mark.parametrize(
    "payload",
    [
        b"synthetic-garbage",
        "bad-json",
        {"version": 1, "text": "", "enabled": True},
        {"version": 1, "text": "字" * 1501, "enabled": True},
        {"version": 1, "text": TEXT, "enabled": "yes"},
        {"version": 2, "text": TEXT, "enabled": True},
        {"version": 1, "text": TEXT, "enabled": True, "extra": 1},
    ],
)
def test_v2_with_tampered_row_is_unavailable(vault, key, payload):
    import json

    vault.put_instructions(TEXT, True)
    if isinstance(payload, dict):
        blob = Fernet(key).encrypt(json.dumps(payload).encode("utf-8"))
    elif isinstance(payload, str):
        blob = Fernet(key).encrypt(payload.encode("utf-8"))
    else:
        blob = payload
    with closing(sqlite3.connect(vault.path)) as conn, conn:
        conn.execute("UPDATE custom_instructions SET ciphertext = ?", (blob,))
    with pytest.raises(VaultUnavailable):
        Vault(vault.path, key)


def test_v2_extra_row_or_missing_table_unavailable(vault, key):
    vault.put_instructions(TEXT, True)
    with closing(sqlite3.connect(vault.path)) as conn, conn:
        row = conn.execute("SELECT ciphertext, updated_at FROM custom_instructions").fetchone()
        conn.execute("INSERT INTO custom_instructions VALUES ('second', ?, ?)", row)
    with pytest.raises(VaultUnavailable):
        Vault(vault.path, key)
    with closing(sqlite3.connect(vault.path)) as conn, conn:
        conn.execute("DROP TABLE custom_instructions")
    with pytest.raises(VaultUnavailable):
        Vault(vault.path, key)


# ── 端點 ──


def make_client(tmp_path, vault):
    app = create_app(
        web_dist=None,
        settings=Settings(_env_file=None, data_dir=tmp_path),
        vault=vault,
        ollama_transport=httpx.MockTransport(lambda r: httpx.Response(503)),
    )
    return TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1))


def test_api_roundtrip_no_store(tmp_path, vault):
    with make_client(tmp_path, vault) as client:
        missing = client.get("/v1/custom-instructions", headers=ORIGIN)
        assert missing.status_code == 404 and missing.json() == {"code": "INSTRUCTIONS_NOT_SET"}
        put = client.put("/v1/custom-instructions", json={"text": TEXT, "enabled": True}, headers=ORIGIN)
        assert put.status_code == 200 and put.headers["cache-control"] == "no-store"
        assert put.json()["text"] == TEXT and put.json()["verdict"] is not None
        got = client.get("/v1/custom-instructions", headers=ORIGIN)
        assert got.status_code == 200 and got.headers["cache-control"] == "no-store"
        assert got.json()["text"] == TEXT and got.json()["enabled"] is True
        assert client.delete("/v1/custom-instructions", headers=ORIGIN).status_code == 204
        assert client.delete("/v1/custom-instructions", headers=ORIGIN).status_code == 204
        assert client.get("/v1/custom-instructions", headers=ORIGIN).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"text": "字" * 1501, "enabled": True},
        {"text": "", "enabled": True},
        {"text": "   ", "enabled": True},
        {"text": TEXT},
        {"text": TEXT, "enabled": True, "secret_field": TEXT},
    ],
)
def test_api_rejects_without_echo_or_write(tmp_path, vault, body):
    with make_client(tmp_path, vault) as client:
        response = client.put("/v1/custom-instructions", json=body, headers=ORIGIN)
        assert response.status_code == 422
        assert (
            TEXT not in response.text
            and "字字字" not in response.text
            and "secret_field" not in response.text
        )
    assert vault.get_instructions() is None


def test_api_length_boundary(tmp_path, vault):
    with make_client(tmp_path, vault) as client:
        ok = client.put(
            "/v1/custom-instructions", json={"text": "字" * 1500, "enabled": True}, headers=ORIGIN
        )
        assert ok.status_code == 200


def test_api_requires_json_and_same_origin(tmp_path, vault):
    with make_client(tmp_path, vault) as client:
        media = client.put(
            "/v1/custom-instructions",
            content=b'{"text": "x", "enabled": true}',
            headers={**ORIGIN, "Content-Type": "text/plain"},
        )
        assert media.status_code == 415
        foreign = client.put(
            "/v1/custom-instructions",
            json={"text": TEXT, "enabled": True},
            headers={"Origin": "http://evil.example"},
        )
        assert foreign.status_code == 403
    assert vault.get_instructions() is None


def test_api_vault_unavailable(tmp_path):
    with make_client(tmp_path, None) as client:
        response = client.put("/v1/custom-instructions", json={"text": TEXT, "enabled": True}, headers=ORIGIN)
        assert response.status_code == 503 and response.json() == {"code": "VAULT_UNAVAILABLE"}


def test_no_backup_endpoint(tmp_path, vault):
    with make_client(tmp_path, vault) as client:
        paths = client.app.openapi()["paths"]
    assert not [p for p in paths if "backup" in p]
