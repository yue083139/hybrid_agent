"""金鑰庫只提供加密寫入、刪除與遮罩狀態；解密位於獨立模組。"""

import json
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from cryptography.fernet import Fernet
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from hybrid_gateway.exposure import normalize, valid_rule_text
from hybrid_gateway.master_key import VaultUnavailable
from hybrid_gateway.storage_paths import checked_path, secure_directory, secure_file

PROVIDERS = ("openai", "gemini", "anthropic")
RULE_LISTS = ("allow", "mask", "deny")
RULE_LIMIT = 500
SCHEMA_VERSION = 1
RULES_TABLE = (
    "CREATE TABLE exposure_rules (id TEXT PRIMARY KEY, list TEXT NOT NULL, "
    "ciphertext BLOB NOT NULL, created_at TEXT NOT NULL)"
)
TABLE_SHAPES = {
    "api_keys": [
        ("provider", "TEXT", 0, 1),
        ("ciphertext", "BLOB", 1, 0),
        ("last4", "TEXT", 1, 0),
        ("updated_at", "TEXT", 1, 0),
    ],
    "exposure_rules": [
        ("id", "TEXT", 0, 1),
        ("list", "TEXT", 1, 0),
        ("ciphertext", "BLOB", 1, 0),
        ("created_at", "TEXT", 1, 0),
    ],
}
TABLE_KEYS = {"api_keys": "provider", "exposure_rules": "id"}


class RulesUnavailable(Exception):
    pass


class RuleDuplicate(Exception):
    pass


class RuleLimit(Exception):
    pass


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[0-9a-f]{32}$")
    list: str
    text: str
    created_at: datetime


def decrypt_rule(cipher: Fernet, row) -> Rule:
    rule_id, kind, encrypted, stamp = row
    payload = json.loads(cipher.decrypt(encrypted))
    if (
        not isinstance(payload, dict)
        or set(payload) != {"version", "id", "list", "text"}
        or type(payload["version"]) is not int
        or payload["version"] != 1
        or payload["id"] != rule_id
        or payload["list"] != kind
        or kind not in RULE_LISTS
        or not valid_rule_text(kind, payload["text"])
    ):
        raise ValueError()
    created = datetime.fromisoformat(stamp)
    if created.tzinfo is None:
        raise ValueError()
    return Rule(id=rule_id, list=kind, text=payload["text"], created_at=created)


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
            secure_directory(self.path.parent)
            if self.path.exists():
                secure_file(self.path)
                self.validate_existing(self.path, master)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(self.connect()) as conn:
                conn.isolation_level = None
                conn.execute("BEGIN IMMEDIATE")
                try:
                    conn.execute(
                        "CREATE TABLE IF NOT EXISTS api_keys (provider TEXT PRIMARY KEY, "
                        "ciphertext BLOB NOT NULL, last4 TEXT NOT NULL, updated_at TEXT NOT NULL)"
                    )
                    # 只有 user_version=0 的舊庫才建表；已升版卻缺表由 validate_existing 判竄改。
                    if conn.execute("PRAGMA user_version").fetchone()[0] == 0:
                        conn.execute(RULES_TABLE)
                        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
                    conn.execute("COMMIT")
                except Exception:
                    conn.execute("ROLLBACK")
                    raise
        except Exception:
            raise VaultUnavailable() from None

    def connect(self):
        checked_path(self.path)
        if not self.path.exists():
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
            os.close(descriptor)
            secure_file(self.path, created=True)
        else:
            secure_file(self.path)
        for suffix in ("-journal", "-wal", "-shm"):
            sidecar = self.path.with_name(self.path.name + suffix)
            if sidecar.exists() or sidecar.is_symlink():
                secure_file(sidecar)
        conn = sqlite3.connect(self.path)
        try:
            conn.execute("PRAGMA synchronous=FULL")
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
                version = conn.execute("PRAGMA user_version").fetchone()[0]
                names = sorted(
                    r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
                )
                # 只接受「版本 0 且只有金鑰表」或「版本 1 且兩表俱在」；其餘視同竄改。
                expected = {0: ["api_keys"], SCHEMA_VERSION: ["api_keys", "exposure_rules"]}.get(version)
                if names != expected:
                    raise ValueError()
                if conn.execute(
                    "SELECT name FROM sqlite_master WHERE type IN ('view', 'trigger')"
                ).fetchall():
                    raise ValueError()
                for table in names:
                    columns = conn.execute(f"PRAGMA table_xinfo({table})").fetchall()
                    if [(c[1], c[2], c[3], c[5]) for c in columns] != TABLE_SHAPES[table]:
                        raise ValueError()
                    if any(c[4] is not None or c[6] != 0 for c in columns):
                        raise ValueError()
                    index = f"sqlite_autoindex_{table}_1"
                    indexes = conn.execute(f"PRAGMA index_list({table})").fetchall()
                    if [(i[1], i[2], i[3], i[4]) for i in indexes] != [(index, 1, "pk", 0)]:
                        raise ValueError()
                    if conn.execute(f"PRAGMA index_info({index})").fetchall() != [(0, 0, TABLE_KEYS[table])]:
                        raise ValueError()
                    if conn.execute(f"PRAGMA foreign_key_list({table})").fetchall():
                        raise ValueError()
                cipher = Fernet(master)
                if "exposure_rules" in names:
                    for row in conn.execute("SELECT id, list, ciphertext, created_at FROM exposure_rules"):
                        decrypt_rule(cipher, row)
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

    # 類別內已有 list 方法，回傳註記不能寫 list[...]。
    def list_rules(self):
        try:
            with closing(self.connect()) as conn, conn:
                rows = conn.execute(
                    "SELECT id, list, ciphertext, created_at FROM exposure_rules ORDER BY created_at, id"
                ).fetchall()
            cipher = Fernet(self.master)
            return [decrypt_rule(cipher, row) for row in rows]
        except Exception:
            raise RulesUnavailable() from None

    def add_rule(self, kind: str, text: str) -> Rule:
        if not valid_rule_text(kind, text):
            raise ValueError("規則不合格")
        existing = self.list_rules()
        if len(existing) >= RULE_LIMIT:
            raise RuleLimit()
        if any(r.list == kind and normalize(r.text) == normalize(text) for r in existing):
            raise RuleDuplicate()
        rule = Rule(id=uuid4().hex, list=kind, text=text, created_at=datetime.now(UTC))
        payload = json.dumps({"version": 1, "id": rule.id, "list": kind, "text": text}).encode("utf-8")
        try:
            with closing(self.connect()) as conn, conn:
                conn.execute(
                    "INSERT INTO exposure_rules VALUES (?, ?, ?, ?)",
                    (rule.id, kind, Fernet(self.master).encrypt(payload), rule.created_at.isoformat()),
                )
        except Exception:
            raise RulesUnavailable() from None
        return rule

    def delete_rule(self, rule_id: str) -> bool:
        try:
            with closing(self.connect()) as conn, conn:
                return conn.execute("DELETE FROM exposure_rules WHERE id = ?", (rule_id,)).rowcount == 1
        except Exception:
            raise RulesUnavailable() from None
