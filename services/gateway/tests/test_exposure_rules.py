"""出境名單的加密保存、結構版本與管理端點；只用合成字詞。"""

import logging
import sqlite3
from contextlib import closing

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr

from hybrid_gateway import vault as vault_module
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.master_key import VaultUnavailable
from hybrid_gateway.storage_ops import vault_has_data
from hybrid_gateway.vault import RuleDuplicate, RuleLimit, RulesUnavailable, Vault

SECRET = "sk-" + "0" * 24
ORIGIN = {"Origin": "http://127.0.0.1:8000"}


@pytest.fixture
def key():
    return Fernet.generate_key()


@pytest.fixture
def vault(tmp_path, key):
    return Vault(tmp_path / "vault.db", key)


def tables(path):
    with closing(sqlite3.connect(path)) as conn:
        query = "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        names = [r[0] for r in conn.execute(query)]
        return names, conn.execute("PRAGMA user_version").fetchone()[0]


def test_new_vault_has_rules_table_and_version(vault):
    # custom-instructions 起金鑰庫為版本 2（多自訂指示表）
    assert tables(vault.path) == (["api_keys", "custom_instructions", "exposure_rules"], 2)


def test_add_list_delete_and_text_encrypted(vault):
    rule = vault.add_rule("deny", "鳳凰計畫")
    assert len(rule.id) == 32 and rule.list == "deny" and rule.text == "鳳凰計畫"
    assert [(r.list, r.text) for r in vault.list_rules()] == [("deny", "鳳凰計畫")]
    assert "鳳凰計畫".encode() not in vault.path.read_bytes()
    assert vault.delete_rule(rule.id) is True
    assert vault.delete_rule(rule.id) is False
    assert vault.list_rules() == []


def test_duplicate_after_normalization(vault):
    vault.add_rule("mask", "PROJ-A")
    with pytest.raises(RuleDuplicate):
        vault.add_rule("mask", "ｐｒｏｊ－ａ")
    vault.add_rule("deny", "PROJ-A")


def test_rule_limit(vault, monkeypatch):
    monkeypatch.setattr(vault_module, "RULE_LIMIT", 2)
    vault.add_rule("deny", "甲甲")
    vault.add_rule("deny", "乙乙")
    with pytest.raises(RuleLimit):
        vault.add_rule("deny", "丙丙")


@pytest.mark.parametrize(
    ("kind", "text"),
    [
        ("allow", SECRET),
        ("allow", "password: x"),
        ("deny", "一"),
        ("deny", "兩行\n文字"),
        ("block", "鳳凰計畫"),
    ],
)
def test_invalid_rules_rejected(vault, kind, text):
    with pytest.raises(ValueError):
        vault.add_rule(kind, text)
    assert vault.list_rules() == []


def test_legacy_vault_upgrades_and_keeps_keys(tmp_path, key):
    path = tmp_path / "vault.db"
    Vault(path, key).put("openai", SecretStr(SECRET))
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("DROP TABLE exposure_rules")
        conn.execute("DROP TABLE custom_instructions")
        conn.execute("PRAGMA user_version = 0")
    assert tables(path) == (["api_keys"], 0)
    upgraded = Vault(path, key)
    assert tables(path) == (["api_keys", "custom_instructions", "exposure_rules"], 2)
    assert upgraded.list()[0].configured and upgraded.list_rules() == []


def test_dropped_rules_table_makes_vault_unavailable(vault, key):
    vault.add_rule("deny", "鳳凰計畫")
    with closing(sqlite3.connect(vault.path)) as conn, conn:
        conn.execute("DROP TABLE exposure_rules")
    with pytest.raises(VaultUnavailable):
        Vault(vault.path, key)


def test_corrupt_rule_row_unavailable(vault, key):
    vault.add_rule("deny", "鳳凰計畫")
    with closing(sqlite3.connect(vault.path)) as conn, conn:
        conn.execute("UPDATE exposure_rules SET ciphertext = ?", (b"synthetic-garbage",))
    with pytest.raises(RulesUnavailable):
        vault.list_rules()
    with pytest.raises(VaultUnavailable):
        Vault(vault.path, key)


def test_has_data_counts_rules_alone(vault):
    assert vault_has_data(vault.path) is False
    vault.add_rule("mask", "王小明")
    assert vault_has_data(vault.path) is True


def make_client(tmp_path, vault):
    settings = Settings(_env_file=None, data_dir=tmp_path)
    app = create_app(
        settings=settings,
        vault=vault,
        ollama_transport=httpx.MockTransport(lambda r: httpx.Response(503)),
    )
    return TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1))


def test_rules_api_roundtrip(tmp_path, vault, caplog):
    caplog.set_level(logging.DEBUG)
    with make_client(tmp_path, vault) as client:
        empty = client.get("/v1/rules")
        assert empty.status_code == 200 and empty.json() == {"rules": []}
        assert empty.headers["cache-control"] == "no-store"
        created = client.post("/v1/rules", json={"list": "deny", "text": "鳳凰計畫"}, headers=ORIGIN)
        assert created.status_code == 201 and created.headers["cache-control"] == "no-store"
        body = created.json()
        assert set(body) == {"id", "list", "text", "created_at"}
        assert client.get("/v1/rules").json()["rules"] == [body]
        duplicate = client.post("/v1/rules", json={"list": "deny", "text": "鳳凰計畫"}, headers=ORIGIN)
        assert duplicate.status_code == 409 and duplicate.json() == {"code": "RULE_DUPLICATE"}
        assert client.delete(f"/v1/rules/{body['id']}", headers=ORIGIN).status_code == 204
        missing = client.delete(f"/v1/rules/{body['id']}", headers=ORIGIN)
        assert missing.status_code == 404 and missing.json() == {"code": "RULE_NOT_FOUND"}
    assert "鳳凰計畫" not in caplog.text


@pytest.mark.parametrize(
    "payload",
    [
        {"list": "allow", "text": SECRET},
        {"list": "deny", "text": "兩行\n文字"},
        {"list": "deny", "text": "一"},
        {"list": "regex", "text": "鳳凰計畫"},
        {"list": "deny", "text": "鳳凰計畫", "extra": SECRET},
    ],
)
def test_rules_api_rejects_without_echo(tmp_path, vault, payload):
    with make_client(tmp_path, vault) as client:
        result = client.post("/v1/rules", json=payload, headers=ORIGIN)
    assert result.status_code == 422
    assert SECRET not in result.text and "鳳凰計畫" not in result.text


def test_rules_api_cross_origin_rejected(tmp_path, vault):
    with make_client(tmp_path, vault) as client:
        result = client.post(
            "/v1/rules", json={"list": "deny", "text": "鳳凰計畫"}, headers={"Origin": "https://evil.example"}
        )
    assert result.status_code == 403 and vault.list_rules() == []


def test_rules_api_uninitialized_vault(tmp_path):
    with make_client(tmp_path, None) as client:
        assert client.get("/v1/rules").json() == {"rules": []}
        result = client.post("/v1/rules", json={"list": "deny", "text": "鳳凰計畫"}, headers=ORIGIN)
    assert result.status_code == 503 and result.json() == {"code": "RULES_UNAVAILABLE"}


def test_rules_api_unavailable_vault(tmp_path):
    (tmp_path / "vault.db").write_bytes(b"synthetic unreadable vault")
    with make_client(tmp_path, None) as client:
        listed = client.get("/v1/rules")
    assert listed.status_code == 503 and listed.json() == {"code": "RULES_UNAVAILABLE"}
