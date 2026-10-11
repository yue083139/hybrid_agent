"""只在新建的具名探針容器／volume 驗證儲存，不使用產品資料或金鑰。"""

import argparse
import json
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

REDIS_IMAGE = (
    "redis@sha256:858f009f9709ce576febc734aa78b8f6d624b82571f9ddb6bda4377c833b3499"
)
PYTHON_IMAGE = (
    "python@sha256:63828510c8b5ccce3bf0d6fabd6f3d17d4effa1ffe690f80a67c8e2d394e03ee"
)
LABEL = "hybrid_agent.probe=chat-history-persistence"
PREFIX = "hybrid-history-probe-"


def require(condition):
    if not condition:
        raise RuntimeError("PROBE_ASSERTION_FAILED")


def docker(*args, data=None, check=True):
    result = subprocess.run(
        ["docker", *args],
        input=data,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=45,
        check=False,
    )
    if check and result.returncode:
        raise RuntimeError("DOCKER_PROBE_FAILED")
    return result


class Resources:
    def __init__(self):
        self.prefix = PREFIX + uuid.uuid4().hex
        self.containers = []
        self.volumes = []

    def volume(self, suffix):
        name = self.prefix + "-" + suffix
        docker("volume", "create", "--label", LABEL, name)
        self.volumes.append(name)
        return name

    def container(
        self,
        suffix,
        image,
        command,
        *,
        volume=None,
        tmpfs=False,
        loopback=False,
        hardened=False,
    ):
        name = self.prefix + "-" + suffix
        args = [
            "create",
            "--name",
            name,
            "--label",
            LABEL,
            "--network",
            "bridge" if loopback else "none",
        ]
        if hardened:
            args += [
                "--user",
                "redis",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges:true",
                "--label",
                "hybrid_agent.history=v1",
            ]
        if loopback:
            args += ["-p", "127.0.0.1::6379"]
        if volume:
            args += ["--mount", f"type=volume,source={volume},target=/data"]
        if tmpfs:
            args += ["--tmpfs", "/data:rw,size=1m"]
        docker(*args, image, *command)
        self.containers.append(name)
        return name

    def remove_container(self, name):
        require(name in self.containers and name.startswith(self.prefix))
        labels = json.loads(
            docker("inspect", name, "--format", "{{json .Config.Labels}}").stdout
        )
        require(labels.get("hybrid_agent.probe") == "chat-history-persistence")
        docker("rm", "-f", name)
        self.containers.remove(name)

    def cleanup(self):
        for name in self.containers.copy():
            self.remove_container(name)
        for name in self.volumes:
            require(name.startswith(self.prefix))
            labels = json.loads(
                docker("volume", "inspect", name, "--format", "{{json .Labels}}").stdout
            )
            require(labels.get("hybrid_agent.probe") == "chat-history-persistence")
            docker("volume", "rm", name)


def redis_command(name, *args, check=True):
    return docker("exec", name, "redis-cli", "--raw", *args, check=check).stdout.strip()


def redis_start(name):
    docker("start", name)
    for _ in range(30):
        if redis_command(name, "PING", check=False) == "PONG":
            return
        time.sleep(0.1)
    raise RuntimeError("REDIS_NOT_READY")


REDIS_COMMAND = [
    "redis-server",
    "--appendonly",
    "yes",
    "--appendfsync",
    "always",
    "--save",
    "",
    "--maxmemory",
    "64mb",
    "--maxmemory-policy",
    "noeviction",
    "--auto-aof-rewrite-percentage",
    "0",
    "--aof-load-truncated",
    "no",
]


def redis_probe(resources, cipher):
    started = time.perf_counter()
    volume = resources.volume("redis-data")
    name = resources.container("redis", REDIS_IMAGE, REDIS_COMMAND, volume=volume)
    redis_start(name)
    version = (
        redis_command(name, "INFO", "server").split("redis_version:")[1].splitlines()[0]
    )
    token = cipher.encrypt("合成會話，刷新後續聊".encode()).decode()
    # WAITAOF 只保證同一連線的先前寫入；不可另開 redis-cli 驗證。
    receipt = docker(
        "exec",
        "-i",
        name,
        "redis-cli",
        "--raw",
        data=f"SET conversation {token}\nWAITAOF 1 0 2000\n",
    ).stdout.splitlines()
    require(receipt == ["OK", "1", "0"])
    checks = {"same_connection_fsync_ack": True}

    def recovered():
        return (
            cipher.decrypt(redis_command(name, "GET", "conversation").encode())
            == "合成會話，刷新後續聊".encode()
        )

    docker("stop", "-t", "5", name)
    redis_start(name)
    checks["normal_restart"] = recovered()
    docker("kill", "--signal", "KILL", name)
    redis_start(name)
    checks["sigkill_recovery"] = recovered()
    docker("stop", "-t", "5", name)
    resources.remove_container(name)
    name = resources.container(
        "redis-recreated", REDIS_IMAGE, REDIS_COMMAND, volume=volume
    )
    redis_start(name)
    checks["container_recreation"] = recovered()
    used_memory = int(
        redis_command(name, "INFO", "memory").split("used_memory:")[1].splitlines()[0]
    )
    oom = redis_command(name, "CONFIG", "SET", "maxmemory", "1")
    require(oom == "OK")
    checks["capacity_rejected"] = redis_command(
        name, "SET", "rejected", token
    ).startswith("OOM")
    require(redis_command(name, "CONFIG", "SET", "maxmemory", "64mb") == "OK")
    checks["no_eviction"] = (
        recovered() and redis_command(name, "EXISTS", "rejected") == "0"
    )
    memory = docker(
        "stats", "--no-stream", "--format", "{{.MemUsage}}", name
    ).stdout.strip()
    docker("stop", "-t", "5", name)
    with tempfile.TemporaryDirectory(prefix=PREFIX) as directory:
        backup = Path(directory) / "backup"
        backup.mkdir()
        docker("cp", f"{name}:/data/.", str(backup))
        files = [file for file in backup.rglob("*") if file.is_file()]
        disk_bytes = sum(file.stat().st_size for file in files)
        checks["no_plaintext_on_disk"] = all(
            "合成會話，刷新後續聊".encode() not in file.read_bytes() for file in files
        )
        restored_volume = resources.volume("redis-restored-data")
        restored = resources.container(
            "redis-restored", REDIS_IMAGE, REDIS_COMMAND, volume=restored_volume
        )
        docker("cp", str(backup) + "/.", f"{restored}:/data")
        redis_start(restored)
        checks["backup_restore"] = (
            cipher.decrypt(redis_command(restored, "GET", "conversation").encode())
            == "合成會話，刷新後續聊".encode()
        )

    faulty = resources.container(
        "redis-disk-full", REDIS_IMAGE, REDIS_COMMAND, tmpfs=True
    )
    redis_start(faulty)
    # 故障只填滿專用 1 MiB tmpfs，不填宿主機磁碟或產品 volume。
    fill = docker(
        "exec",
        "-u",
        "root",
        faulty,
        "sh",
        "-c",
        "dd if=/dev/zero of=/data/fill bs=1024 count=2048",
        check=False,
    )
    require(fill.returncode != 0 and "No space left" in fill.stderr)
    failed_write = docker(
        "exec",
        "-i",
        faulty,
        "redis-cli",
        "--raw",
        data=f"SET rejected {token}\nWAITAOF 1 0 2000\n",
        check=False,
    )
    checks["disk_full_not_acknowledged"] = failed_write.stdout.splitlines() != [
        "OK",
        "1",
        "0",
    ]
    require(all(checks.values()))
    return {
        "engine": "redis",
        "version": version,
        "image": REDIS_IMAGE,
        "checks": checks,
        "used_memory_bytes": used_memory,
        "container_memory": memory,
        "disk_bytes": disk_bytes,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
    }


SQLITE_INIT = """
import json, sqlite3, sys
con=sqlite3.connect('/data/history.db')
assert con.execute('PRAGMA journal_mode=WAL').fetchone()[0]=='wal'
con.execute('PRAGMA synchronous=FULL')
con.execute('CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, body TEXT NOT NULL)')
con.execute('INSERT INTO messages VALUES (1, ?)', (sys.argv[1],))
con.commit()
print(json.dumps({'sqlite_version':sqlite3.sqlite_version,'synchronous':con.execute('PRAGMA synchronous').fetchone()[0]}))
"""


def sqlite_probe(resources, cipher):
    started = time.perf_counter()
    volume = resources.volume("sqlite-data")
    name = resources.container(
        "sqlite",
        PYTHON_IMAGE,
        ["python", "-c", "import time; time.sleep(3600)"],
        volume=volume,
    )
    docker("start", name)
    token = cipher.encrypt("合成 SQLite 會話".encode()).decode()
    info = json.loads(docker("exec", name, "python", "-c", SQLITE_INIT, token).stdout)
    require(info["synchronous"] == 2)
    read = "import sqlite3; print(sqlite3.connect('/data/history.db').execute('SELECT body FROM messages WHERE id=1').fetchone()[0])"

    def recovered():
        return (
            cipher.decrypt(
                docker("exec", name, "python", "-c", read).stdout.strip().encode()
            )
            == "合成 SQLite 會話".encode()
        )

    docker("stop", "-t", "1", name)
    docker("start", name)
    checks = {"normal_restart": recovered()}
    docker("kill", "--signal", "KILL", name)
    docker("start", name)
    checks["sigkill_recovery"] = recovered()
    resources.remove_container(name)
    name = resources.container(
        "sqlite-recreated",
        PYTHON_IMAGE,
        ["python", "-c", "import time; time.sleep(3600)"],
        volume=volume,
    )
    docker("start", name)
    checks["container_recreation"] = recovered()
    backup = "import sqlite3; a=sqlite3.connect('/data/history.db'); a.backup(sqlite3.connect('/data/backup.db'))"
    docker("exec", name, "python", "-c", backup)
    backup_read = read.replace("history.db", "backup.db")
    checks["backup_restore"] = (
        cipher.decrypt(
            docker("exec", name, "python", "-c", backup_read).stdout.strip().encode()
        )
        == "合成 SQLite 會話".encode()
    )
    capacity = """
import sqlite3
con=sqlite3.connect('/data/history.db')
pages=con.execute('PRAGMA page_count').fetchone()[0]
con.execute('PRAGMA max_page_count='+str(pages))
try:
    con.execute('INSERT INTO messages VALUES (2, ?)', ('0'*100000,))
    con.commit()
    raise AssertionError('EXPECTED_FULL')
except sqlite3.OperationalError as e:
    assert e.sqlite_errorcode==sqlite3.SQLITE_FULL
    print('SQLITE_FULL')
"""
    checks["capacity_rejected"] = (
        docker("exec", name, "python", "-c", capacity).stdout.strip() == "SQLITE_FULL"
    )
    checks["no_eviction"] = recovered()
    disk_bytes = int(
        docker(
            "exec",
            name,
            "python",
            "-c",
            "import pathlib; print(sum(p.stat().st_size for p in pathlib.Path('/data').glob('*') if p.is_file()))",
        ).stdout
    )
    checks["no_plaintext_on_disk"] = (
        docker(
            "exec",
            name,
            "python",
            "-c",
            "import pathlib; assert all('合成 SQLite 會話'.encode() not in p.read_bytes() for p in pathlib.Path('/data').glob('*') if p.is_file()); print('passed')",
        ).stdout.strip()
        == "passed"
    )
    memory = docker(
        "stats", "--no-stream", "--format", "{{.MemUsage}}", name
    ).stdout.strip()
    require(all(checks.values()))
    return {
        "engine": "sqlite",
        "version": info["sqlite_version"],
        "image": PYTHON_IMAGE,
        "checks": checks,
        "disk_bytes": disk_bytes,
        "container_memory": memory,
        "elapsed_ms": round((time.perf_counter() - started) * 1000),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    resources = Resources()
    cipher = Fernet(Fernet.generate_key())
    result = {
        "synthetic_only": True,
        "published_ports": [],
        "engines": [],
        "passed": False,
    }
    try:
        result["engines"].append(redis_probe(resources, cipher))
        result["engines"].append(sqlite_probe(resources, cipher))
        try:
            Fernet(Fernet.generate_key()).decrypt(cipher.encrypt(b"synthetic"))
        except InvalidToken:
            result["wrong_key_rejected"] = True
        else:
            raise AssertionError("KEY_CHECK_FAILED")
        result["passed"] = True
    except (
        AssertionError,
        RuntimeError,
        OSError,
        ValueError,
        InvalidToken,
        subprocess.TimeoutExpired,
    ) as error:
        result["failure_type"] = type(error).__name__
    finally:
        try:
            resources.cleanup()
            result["cleanup"] = "passed"
        except (
            AssertionError,
            RuntimeError,
            OSError,
            ValueError,
            subprocess.TimeoutExpired,
        ) as error:
            result["cleanup"] = type(error).__name__
            result["passed"] = False
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
