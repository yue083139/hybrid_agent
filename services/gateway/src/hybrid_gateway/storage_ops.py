"""顯式金鑰初始化及只讀來源移轉；CLI 永不輸出憑證或資料路徑。"""

import argparse
import asyncio
import json
import os
import socket
import sqlite3
import subprocess
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import keyring
from cryptography.fernet import Fernet

from hybrid_gateway.config import get_settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.history_redis import RedisBackend
from hybrid_gateway.master_key import TRUSTED_BACKENDS, VaultUnavailable, acquire_master_key
from hybrid_gateway.storage_lock import LifecycleLock
from hybrid_gateway.storage_paths import checked_path, secure_directory, secure_file
from hybrid_gateway.vault import BACKUP_NAME, BACKUP_PREFIX, Vault


def vault_has_data(path) -> bool:
    """名單列與金鑰列同樣是主密鑰保護的密文；只數金鑰會在主密鑰遺失時生成替代密鑰。"""
    with closing(sqlite3.connect(Path(path).as_uri() + "?mode=ro", uri=True)) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        total = conn.execute("SELECT COUNT(*) FROM api_keys").fetchone()[0]
        if "exposure_rules" in tables:
            total += conn.execute("SELECT COUNT(*) FROM exposure_rules").fetchone()[0]
        if "custom_instructions" in tables:
            total += conn.execute("SELECT COUNT(*) FROM custom_instructions").fetchone()[0]
    return bool(total)


def vault_backups(vault_path) -> list[str]:
    """金鑰庫同目錄的升版備份檔名（不含路徑）；CLI 只印檔名。"""
    folder = Path(vault_path).parent
    if not folder.is_dir():
        return []
    return sorted(
        p.name for p in folder.iterdir() if p.name.startswith(BACKUP_PREFIX) and BACKUP_NAME.fullmatch(p.name)
    )


def delete_vault_backup(vault_path, name: str) -> None:
    """只刪金鑰庫同目錄、名稱完全符合備份格式的檔；其他名稱一律拒絕，不碰任何檔。"""
    if not isinstance(name, str) or not BACKUP_NAME.fullmatch(name):
        raise ValueError()
    folder = checked_path(Path(vault_path).parent)
    target = checked_path(folder / name)
    if target.parent != folder or not target.is_file() or target.is_symlink():
        raise ValueError()
    target.unlink()
    sync_directory(folder)


def trusted_backend():
    backend = keyring.get_keyring()
    kind = type(backend)
    if (kind.__module__, kind.__name__) not in TRUSTED_BACKENDS:
        raise VaultUnavailable()
    if kind.__module__ == "keyring.backends.Windows":
        backend.persist = 2
    return backend


def ensure_key(backend, name, *, has_data, secret=None):
    try:
        # Windows 後端的明確本機持久化亦套用於多 username 的保留寫入。
        backend.persist = 2
        stored = backend.get_password("hybrid_agent", name)
        supplied = secret.get_secret_value() if secret is not None else None
        if supplied is not None:
            Fernet(supplied.encode("ascii"))
            if stored is not None and supplied != stored:
                raise ValueError()
        if stored is None:
            if has_data and supplied is None:
                raise ValueError()
            stored = supplied if supplied is not None else Fernet.generate_key().decode("ascii")
            # 已有資料時，呼叫者必須先以提供的 key 解密驗證才可 import。
        Fernet(stored.encode("ascii"))
        backend.set_password("hybrid_agent", name, stored)
        if backend.get_password("hybrid_agent", name) != stored:
            raise ValueError()
        return stored.encode("ascii")
    except Exception:
        raise VaultUnavailable() from None


def legacy_gateway_stopped(port):
    for candidate in {8000, port}:
        try:
            with socket.create_connection(("127.0.0.1", candidate), timeout=0.3):
                raise VaultUnavailable()
        except OSError:
            pass
    try:
        if os.name == "nt":
            executable = (
                Path(os.environ.get("SystemRoot", "C:/Windows"))
                / "System32/WindowsPowerShell/v1.0/powershell.exe"
            )
            script = (
                "$ErrorActionPreference='Stop'; $p=Get-CimInstance Win32_Process; "
                "if(@($p | Where-Object {$_.ProcessId -ne $PID -and $_.CommandLine -match "
                "'uvicorn.*hybrid_gateway[.]app|hybrid_gateway[.]app.*uvicorn'}).Count){exit 2}; exit 0"
            )
            result = subprocess.run(  # noqa: S603
                [str(executable), "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True,
                timeout=15,
                check=False,
            )
            if result.returncode:
                raise ValueError()
        else:
            proc = Path("/proc")
            if not proc.is_dir():
                raise ValueError()
            for entry in proc.iterdir():
                if entry.name.isdigit():
                    try:
                        command = (entry / "cmdline").read_bytes()
                    except FileNotFoundError:
                        continue
                    if b"uvicorn" in command and b"hybrid_gateway.app" in command:
                        raise ValueError()
    except Exception:
        raise VaultUnavailable() from None


@dataclass
class InitOutcome:
    retention_reset: bool = False


async def initialize(settings, history_backend=None, backend=None):
    with LifecycleLock():
        legacy_gateway_stopped(settings.gateway_port)
        paths = settings.storage_paths
        secure_directory(paths.root)
        secure_directory(paths.vault.parent)
        secure_directory(paths.backups)
        if migration_marker(paths.vault).exists():
            raise VaultUnavailable()
        backend = backend or trusted_backend()
        history_backend = history_backend or RedisBackend(settings.history_redis_port)
        try:
            api_existing = paths.vault.exists()
            api_has_data = vault_has_data(paths.vault) if api_existing else False
            api_value = (
                settings.master_key.get_secret_value()
                if settings.master_key
                else backend.get_password("hybrid_agent", "master-key")
            )
            if api_existing:
                if api_value is None and api_has_data:
                    raise VaultUnavailable()
                validation_key = api_value.encode("ascii") if api_value is not None else Fernet.generate_key()
                Vault.validate_existing(paths.vault, validation_key)
            history_keys = await history_backend.keys()
            history_value = (
                settings.history_master_key.get_secret_value()
                if settings.history_master_key
                else backend.get_password("hybrid_agent", "history-master-key")
            )
            backup_present = any(paths.backups.iterdir())
            if (history_keys or backup_present) and history_value is None:
                raise VaultUnavailable()
            if history_value is not None:
                Fernet(history_value.encode("ascii"))
            if history_keys:
                if history_value is None:
                    raise VaultUnavailable()
                await ConversationStore(history_backend, history_value.encode("ascii")).list()
            api = ensure_key(backend, "master-key", has_data=api_has_data, secret=settings.master_key)
            history = ensure_key(
                backend,
                "history-master-key",
                has_data=bool(history_keys) or backup_present,
                secret=settings.history_master_key,
            )
            # 第二個 username 寫入後再次驗回兩個 domain，保留前半段成功的 key。
            if backend.get_password("hybrid_agent", "master-key") != api.decode(
                "ascii"
            ) or backend.get_password("hybrid_agent", "history-master-key") != history.decode("ascii"):
                raise VaultUnavailable()
            outcome = InitOutcome()
            if history_value is None and not history_keys and not backup_present:
                # 金鑰遺失後刪除全部再初始化：舊保留設定是舊金鑰密文，留著會讓會話端點永久 503。
                # 只在本次新產生金鑰時重置；金鑰仍在時不動（history-data-controls D4，架構 N1）。
                stale = await history_backend.read_setting()
                if stale is not None:
                    try:
                        ConversationStore(history_backend, history).decode_setting(stale)
                    except HistoryError:
                        if not await history_backend.write_setting(None, stale):
                            raise VaultUnavailable() from None
                        outcome.retention_reset = True
            Vault(paths.vault, api)
            return outcome
        except (HistoryError, VaultUnavailable):
            raise VaultUnavailable() from None
        finally:
            await history_backend.close()


def migration_marker(destination):
    return destination.with_name(destination.name + ".migration-incomplete")


def sync_directory(path):
    if os.name != "nt":
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def durable_marker(path, data):
    with path.open("xb") as stream:
        stream.write(json.dumps(data).encode("ascii"))
        stream.flush()
        os.fsync(stream.fileno())
    sync_directory(path.parent)


def migrate_vault(source, destination, master) -> list[str]:
    """只搬金鑰庫本體；回傳來源目錄的升版備份檔名，備份不隨移轉搬移（custom-instructions D4）。"""
    temporary = None
    try:
        source = checked_path(source)
        destination = checked_path(destination)
        if not source.is_file() or destination.exists() or migration_marker(destination).exists():
            raise ValueError()
        Vault.validate_existing(source, master)
        secure_directory(destination.parent)
        marker = migration_marker(destination)
        durable_marker(marker, {"version": 1, "state": "incomplete"})
        temporary = destination.parent / (".vault-migration-" + str(uuid4()))
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as old:
            with closing(sqlite3.connect(temporary)) as new:
                new.execute("PRAGMA synchronous=FULL")
                old.backup(new)
        if os.name != "nt":
            temporary.chmod(0o600)
        secure_file(temporary, created=True)
        Vault.validate_existing(temporary, master)
        with temporary.open("r+b") as stream:
            os.fsync(stream.fileno())
        os.link(temporary, destination)
        sync_directory(destination.parent)
        temporary.unlink()
        temporary = None
        # 完成標記先耐久落盤；未完成標記最後移除才能啟用。
        durable_marker(
            destination.with_name(destination.name + ".migration-complete"),
            {"version": 1, "state": "complete"},
        )
        marker.unlink()
        sync_directory(destination.parent)
        return vault_backups(source)
    except Exception:
        raise VaultUnavailable() from None
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description="安全儲存維運；先停止所有 gateway")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("init")
    migration = sub.add_parser("migrate-vault")
    migration.add_argument("--source", required=True, type=Path)
    removal = sub.add_parser("delete-vault-backup")
    removal.add_argument("--name", required=True)
    args = parser.parse_args(argv)
    try:
        settings = get_settings()
        if args.action == "init":
            outcome = asyncio.run(initialize(settings))
            if outcome.retention_reset:
                print("HISTORY_RETENTION_RESET")
        elif args.action == "delete-vault-backup":
            with LifecycleLock():
                legacy_gateway_stopped(settings.gateway_port)
                delete_vault_backup(settings.storage_paths.vault, args.name)
        else:
            with LifecycleLock():
                legacy_gateway_stopped(settings.gateway_port)
                left = migrate_vault(
                    args.source, settings.storage_paths.vault, acquire_master_key(settings.master_key)
                )
            for name in left:
                print("VAULT_BACKUP_NOT_MIGRATED " + name)
        print("STORAGE_OPERATION_OK")
        return 0
    except Exception:
        print("STORAGE_OPERATION_FAILED")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
