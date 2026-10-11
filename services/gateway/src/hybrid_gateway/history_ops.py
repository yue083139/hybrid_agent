"""本機冷備份及顯式初始化；所有輸出只含固定狀態。"""

import argparse
import asyncio
import json
import re
import shutil
import socket
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from hybrid_gateway.config import get_settings
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.storage_paths import checked_path, directory_acl, secure_directory, secure_file

IMAGE = "redis@sha256:858f009f9709ce576febc734aa78b8f6d624b82571f9ddb6bda4377c833b3499"
CONTAINER = "hybrid-agent-history"
OWNED = re.compile(r"^backup-[0-9a-f-]{36}$")


def managed_root(root):
    if root.is_symlink():
        raise HistoryError()
    resolved = root.resolve()
    if resolved != root.absolute():
        raise HistoryError()
    return resolved


def prune_backups(root: Path, *, now=None):
    if not root.exists():
        return
    resolved = managed_root(root)
    now = now or datetime.now(UTC)
    try:
        for item in root.iterdir():
            if not OWNED.fullmatch(item.name):
                continue
            if item.is_symlink() or not item.is_dir() or item.resolve().parent != resolved:
                raise ValueError()
            metadata = item / "metadata.json"
            if metadata.is_symlink():
                raise ValueError()
            data = json.loads(metadata.read_text(encoding="utf-8"))
            created = datetime.fromisoformat(data["created_at"])
            if data["version"] != 1 or data["image"] != IMAGE or created.tzinfo is None:
                raise ValueError()
            if created < now - timedelta(days=7):
                if any(path.is_symlink() for path in item.rglob("*")):
                    raise ValueError()
                shutil.rmtree(item)
    except Exception:
        raise HistoryError() from None


def docker(*args):
    try:
        executable = shutil.which("docker")
        if executable is None:
            raise HistoryError()
        # 僅維運 CLI 的固定子命令及本機路徑，不接 HTTP 輸入。
        result = subprocess.run([executable, *args], capture_output=True, timeout=45, check=False)  # noqa: S603
        if result.returncode:
            raise ValueError()
        return result.stdout
    except Exception:
        raise HistoryError() from None


def gateway_stopped(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            pass
    except OSError:
        return
    raise HistoryError("HISTORY_UNAVAILABLE")


def cold_backup(root, port):
    gateway_stopped(port)
    root = secure_directory(checked_path(root))
    prune_backups(root)
    labels = json.loads(docker("inspect", "--format", "{{json .Config.Labels}}", CONTAINER))
    image = docker("inspect", "--format", "{{.Config.Image}}", CONTAINER).decode().strip()
    if labels.get("hybrid_agent.history") != "v1" or image != IMAGE:
        raise HistoryError()
    folder = secure_directory(root / ("backup-" + str(uuid4())))
    metadata = {"version": 1, "image": IMAGE, "created_at": datetime.now(UTC).isoformat(), "complete": False}
    (folder / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    secure_file(folder / "metadata.json", created=True)
    docker("stop", "--time", "10", CONTAINER)
    try:
        docker("cp", CONTAINER + ":/data/appendonlydir", str(folder / "aof"))
        if not (folder / "aof/appendonly.aof.manifest").is_file():
            raise HistoryError()
        # 只處理本次新建的專用備份樹；不修正既有使用者目錄。
        for path in sorted(folder.rglob("*"), key=lambda p: len(p.parts)):
            checked_path(path)
            if path.is_dir():
                directory_acl(path, created=True)
            else:
                secure_file(path, created=True)
        metadata["complete"] = True
        (folder / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    finally:
        docker("start", CONTAINER)
    prune_backups(root)


async def init(settings):
    # 舊命令亦走使用者全域鎖，不得保留另一條可替換 key 的入口。
    from hybrid_gateway.storage_ops import initialize

    await initialize(settings)


def main(argv=None):
    parser = argparse.ArgumentParser(description="本機會話維運；執行前須停止 gateway")
    parser.add_argument("action", choices=["init-key", "backup", "prune"])
    args = parser.parse_args(argv)
    try:
        settings = get_settings()
        if args.action == "init-key":
            asyncio.run(init(settings))
        elif args.action == "backup":
            cold_backup(settings.history_backups_path, settings.gateway_port)
        else:
            prune_backups(settings.history_backups_path)
        print("HISTORY_OPERATION_OK")
        return 0
    except Exception:
        print("HISTORY_OPERATION_FAILED")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
