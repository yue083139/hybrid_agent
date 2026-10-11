"""金鑰庫只提供加密寫入、刪除與遮罩狀態；解密位於獨立模組。"""

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from cryptography.fernet import Fernet
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from hybrid_gateway.master_key import VaultUnavailable
from hybrid_gateway.storage_paths import checked_path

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
            checked_path(self.path)
            if self.path.exists():
                self.validate_existing(self.path, master)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(self.connect()) as conn, conn:
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS api_keys (provider TEXT PRIMARY KEY, "
                    "ciphertext BLOB NOT NULL, last4 TEXT NOT NULL, updated_at TEXT NOT NULL)"
                )
        except Exception:
            raise VaultUnavailable() from None

    def connect(self):
        checked_path(self.path)
        conn = sqlite3.connect(self.path)
        try:
            conn.execute("PRAGMA synchronous=FULL")
            if __import__("os").name != "nt":
                self.path.chmod(0o600)
            return conn
        except Exception:
            conn.close()
            raise VaultUnavailable() from None

    @staticmethod
    def validate_existing(path, master):
        try:
            checked_path(path)
            with closing(sqlite3.connect(Path(path).as_uri() + "?mode=ro", uri=True)) as conn:
                if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError()
                columns = conn.execute("PRAGMA table_xinfo(api_keys)").fetchall()
                if [(c[1], c[2], c[3], c[5]) for c in columns] != [
                    ("provider", "TEXT", 0, 1),
                    ("ciphertext", "BLOB", 1, 0),
                    ("last4", "TEXT", 1, 0),
                    ("updated_at", "TEXT", 1, 0),
                ]:
                    raise ValueError()
                if conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall() != [
                    ("api_keys",)
                ]:
                    raise ValueError()
                if conn.execute(
                    "SELECT name FROM sqlite_master WHERE type IN ('view', 'trigger')"
                ).fetchall():
                    raise ValueError()
                if any(c[4] is not None or c[6] != 0 for c in columns):
                    raise ValueError()
                cipher = Fernet(master)
                for provider, encrypted, last4, stamp in conn.execute("SELECT * FROM api_keys"):
                    payload = json.loads(cipher.decrypt(encrypted))
                    secret = payload.get("api_key")
                    if (
                        provider not in PROVIDERS
                        or set(payload) != {"version", "provider", "api_key"}
                        or type(payload["version"]) is not int
                        or payload["version"] != 1
                        or payload["provider"] != provider
                        or not isinstance(secret, str)
                        or len(secret) < 20
                        or any(c.isspace() for c in secret)
                        or secret[-4:] != last4
                        or datetime.fromisoformat(stamp).tzinfo is None
                    ):
                        raise ValueError()
        except Exception:
            raise VaultUnavailable() from None

    def list(self) -> list[KeyStatus]:
        try:
            with closing(self.connect()) as conn, conn:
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
            with closing(self.connect()) as conn, conn:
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
            with closing(self.connect()) as conn, conn:
                conn.execute("DELETE FROM api_keys WHERE provider = ?", (provider,))
        except Exception:
            raise VaultUnavailable() from None
