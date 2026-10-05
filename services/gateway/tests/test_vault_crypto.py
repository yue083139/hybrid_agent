import base64
import sqlite3

import pytest
from pydantic import SecretStr

from hybrid_gateway.master_key import VaultUnavailable
from hybrid_gateway.vault import Vault

KEY = "sk-" + "0" * 24
MASTER = base64.urlsafe_b64encode(b"0" * 32)


def test_ciphertext_not_plaintext_and_tamper_rejected(tmp_path):
    vault = Vault(tmp_path / "vault.db", MASTER)
    status = vault.put("openai", SecretStr(KEY))
    assert status.last4 == "0000"
    assert KEY.encode() not in (tmp_path / "vault.db").read_bytes()
    assert vault.list()[0].configured
    with sqlite3.connect(vault.path) as conn:
        conn.execute("UPDATE api_keys SET ciphertext = ?", (b"tampered",))
    from hybrid_gateway.vault_secret import get_secret

    with pytest.raises(VaultUnavailable):
        get_secret("openai", vault=vault)


def test_wrong_master_and_deleted_secret(tmp_path):
    from hybrid_gateway.vault_secret import get_secret

    first = Vault(tmp_path / "vault.db", MASTER)
    first.put("openai", SecretStr(KEY))
    wrong = Vault(first.path, base64.urlsafe_b64encode(b"1" * 32))
    with pytest.raises(VaultUnavailable):
        get_secret("openai", vault=wrong)
    assert get_secret("openai", vault=first).get_secret_value() == KEY
    first.delete("openai")
    assert get_secret("openai", vault=first) is None
    first.delete("openai")


def test_unsafe_metadata_not_returned(tmp_path):
    vault = Vault(tmp_path / "vault.db", MASTER)
    vault.put("openai", SecretStr(KEY))
    with sqlite3.connect(vault.path) as conn:
        conn.execute("UPDATE api_keys SET last4 = ?", (KEY,))
    with pytest.raises(VaultUnavailable):
        vault.list()


def test_ciphertext_cannot_be_transplanted_between_providers(tmp_path):
    from hybrid_gateway.vault_secret import get_secret

    vault = Vault(tmp_path / "vault.db", MASTER)
    vault.put("openai", SecretStr(KEY))
    vault.put("gemini", SecretStr("0" * 24))
    with sqlite3.connect(vault.path) as conn:
        conn.execute(
            "UPDATE api_keys SET ciphertext = (SELECT ciphertext FROM api_keys WHERE provider = 'openai') "
            "WHERE provider = 'gemini'"
        )
    with pytest.raises(VaultUnavailable):
        get_secret("gemini", vault=vault)
