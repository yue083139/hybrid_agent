"""只有 egress 可匯入此解密介面；明文不寫入日誌或例外。"""

import json
import sqlite3
from contextlib import closing

from cryptography.fernet import Fernet
from pydantic import SecretStr

from hybrid_gateway.master_key import VaultUnavailable


def get_secret(provider: str, *, vault=None) -> SecretStr | None:
    try:
        if vault is None:
            raise VaultUnavailable()
        with closing(sqlite3.connect(vault.path)) as conn, conn:
            row = conn.execute("SELECT ciphertext FROM api_keys WHERE provider = ?", (provider,)).fetchone()
        if row is None:
            return None
        payload = json.loads(Fernet(vault.master).decrypt(row[0]).decode("utf-8"))
        if (
            not isinstance(payload, dict)
            or set(payload) != {"version", "provider", "api_key"}
            or type(payload["version"]) is not int
            or payload["version"] != 1
            or payload["provider"] != provider
            or not isinstance(payload["api_key"], str)
            or len(payload["api_key"]) < 20
            or any(c.isspace() for c in payload["api_key"])
        ):
            raise VaultUnavailable()
        return SecretStr(payload["api_key"])
    except Exception:
        raise VaultUnavailable() from None
