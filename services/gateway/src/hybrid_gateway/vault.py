"""金鑰庫只提供加密寫入、刪除與遮罩狀態；解密位於獨立模組。"""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from cryptography.fernet import Fernet
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from hybrid_gateway.master_key import VaultUnavailable

PROVIDERS = ("openai", "gemini", "anthropic")


class KeyStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str
    configured: bool
    last4: str | None = Field(default=None, max_length=4)
    updated_at: datetime | None = None


class Vault:
    def __init__(self, path: Path, master: bytes):
        self.path = Path(path)
        self.master = master
        try:
            Fernet(master)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path)) as conn, conn:
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS api_keys (provider TEXT PRIMARY KEY, "
                    "ciphertext BLOB NOT NULL, last4 TEXT NOT NULL, updated_at TEXT NOT NULL)"
                )
        except Exception:
            raise VaultUnavailable() from None

    def list(self) -> list[KeyStatus]:
        try:
            with closing(sqlite3.connect(self.path)) as conn, conn:
                rows = conn.execute("SELECT provider, last4, updated_at FROM api_keys").fetchall()
            statuses = {}
            for provider, last4, updated_at in rows:
                if provider not in PROVIDERS or not isinstance(last4, str) or len(last4) != 4:
                    raise VaultUnavailable()
                timestamp = datetime.fromisoformat(updated_at)
                if timestamp.tzinfo is None:
                    raise VaultUnavailable()
                statuses[provider] = KeyStatus(
                    provider=provider, configured=True, last4=last4, updated_at=timestamp
                )
            return [statuses.get(p, KeyStatus(provider=p, configured=False)) for p in PROVIDERS]
        except Exception:
            raise VaultUnavailable() from None

    def put(self, provider: str, secret: SecretStr) -> KeyStatus:
        try:
            if provider not in PROVIDERS:
                raise VaultUnavailable()
            value = secret.get_secret_value()
            if len(value) < 20 or any(c.isspace() for c in value):
                raise VaultUnavailable()
            payload = json.dumps({"version": 1, "provider": provider, "api_key": value}).encode("utf-8")
            ciphertext = Fernet(self.master).encrypt(payload)
            stamp = datetime.now(UTC)
            with closing(sqlite3.connect(self.path)) as conn, conn:
                conn.execute(
                    "INSERT OR REPLACE INTO api_keys VALUES (?, ?, ?, ?)",
                    (provider, ciphertext, value[-4:], stamp.isoformat()),
                )
            return KeyStatus(provider=provider, configured=True, last4=value[-4:], updated_at=stamp)
        except Exception:
            raise VaultUnavailable() from None

    def delete(self, provider: str) -> None:
        try:
            if provider not in PROVIDERS:
                raise VaultUnavailable()
            with closing(sqlite3.connect(self.path)) as conn, conn:
                conn.execute("DELETE FROM api_keys WHERE provider = ?", (provider,))
        except Exception:
            raise VaultUnavailable() from None
