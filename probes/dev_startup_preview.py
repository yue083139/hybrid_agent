"""以真正 make dev 與 Ollama 開合成驗收頁；不讀正式金鑰或資料。"""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from conversation_store_probe import (
    REDIS_COMMAND,
    REDIS_IMAGE,
    Resources,
    docker,
    redis_start,
)
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]

HOOK = """import os
from pathlib import Path
from hybrid_gateway import egress, storage_lock, storage_paths
root=Path(os.environ['HYBRID_PREVIEW_ROOT'])
storage_paths.profile_root=lambda: root/'profile'
storage_lock.profile_root=storage_paths.profile_root
async def blocked_cloud(*args, **kwargs):
    raise egress.DispatchFailure('PROVIDER_UNAVAILABLE', 503)
egress.call_provider=blocked_cloud
egress.provider_metadata=blocked_cloud
"""


class MemoryKeys:
    def __init__(self):
        self.values = {}

    def get_password(self, service, name):
        return self.values.get(name)

    def set_password(self, service, name, value):
        self.values[name] = value


def main():
    resources = Resources()
    child = None
    with tempfile.TemporaryDirectory(prefix="hybrid-dev-preview-") as temporary:
        root = Path(temporary)
        try:
            container = resources.container(
                "redis",
                REDIS_IMAGE,
                ["256mb" if item == "64mb" else item for item in REDIS_COMMAND],
                volume=resources.volume("aof"),
                loopback=True,
                hardened=True,
            )
            redis_start(container)
            endpoint = docker("port", container, "6379/tcp").stdout.strip()
            redis_port = int(endpoint.rsplit(":", 1)[1])
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 18425))
            hooks = root / "hooks"
            hooks.mkdir()
            (hooks / "sitecustomize.py").write_text(HOOK, encoding="utf-8")
            env = {
                **os.environ,
                "HYBRID_PREVIEW_ROOT": str(root),
                "HYBRID_DATA_DIR": str(root / "data"),
                "HYBRID_VAULT_PATH": str(root / "data/vault.db"),
                "HYBRID_HISTORY_BACKUPS_PATH": str(root / "data/history-backups"),
                "HYBRID_HISTORY_REDIS_PORT": str(redis_port),
                "HYBRID_GATEWAY_PORT": "18425",
                "HYBRID_MASTER_KEY": Fernet.generate_key().decode("ascii"),
                "HYBRID_HISTORY_MASTER_KEY": Fernet.generate_key().decode("ascii"),
                "HYBRID_OLLAMA_BASE_URL": "http://127.0.0.1:11434",
                "HYBRID_OLLAMA_CLASSIFIER_MODEL": "qwen3:4b",
                "PYTHONPATH": os.pathsep.join(
                    [str(hooks), str(ROOT / "services/gateway/src")]
                ),
                "PYTHONUTF8": "1",
                "UV_LINK_MODE": "copy",
            }
            # 此合成 profile、雙 key 與 Redis 完全隔離，故只在 fixture 略過舊服務檢查。
            script = (
                "import asyncio; from hybrid_gateway import storage_ops; "
                "from hybrid_gateway.config import get_settings; "
                "from dev_startup_preview import MemoryKeys; "
                "storage_ops.legacy_gateway_stopped=lambda port:None; "
                "asyncio.run(storage_ops.initialize(get_settings(),backend=MemoryKeys()))"
            )
            env["PYTHONPATH"] += os.pathsep + str(ROOT / "probes")
            subprocess.run([sys.executable, "-c", script], env=env, check=True)
            child = subprocess.Popen(["make", "dev"], cwd=ROOT, env=env)
            started = time.monotonic()
            deadline = started + 1900
            with httpx.Client(trust_env=False, timeout=3) as client:
                while time.monotonic() < deadline:
                    if child.poll() is not None:
                        raise RuntimeError("DEV_PREVIEW_START_FAILED")
                    try:
                        response = client.get("http://127.0.0.1:18425/readyz")
                        if response.status_code == 200:
                            report = {
                                "synthetic_only": True,
                                "readyz_http": 200,
                                "page_http": client.get(
                                    "http://127.0.0.1:18425/"
                                ).status_code,
                                "cloud_disabled": client.get(
                                    "http://127.0.0.1:11434/api/status"
                                ).json()["cloud"]["disabled"],
                                "model": "qwen3:4b",
                                "startup_seconds": round(time.monotonic() - started, 2),
                            }
                            output = (
                                ROOT
                                / "probes/results/2026-10-11-dev-startup-preview.json"
                            )
                            output.write_text(
                                json.dumps(report, indent=2) + "\n", encoding="utf-8"
                            )
                            print(json.dumps(report), flush=True)
                            print(
                                "合成驗收頁：http://127.0.0.1:18425；請勿輸入真實憑證。",
                                flush=True,
                            )
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(1)
                else:
                    raise RuntimeError("DEV_PREVIEW_READY_TIMEOUT")
            child.wait()
        except KeyboardInterrupt:
            pass
        finally:
            if child is not None and child.poll() is None:
                if os.name == "nt":
                    taskkill = (
                        Path(os.environ.get("SystemRoot", "C:/Windows"))
                        / "System32/taskkill.exe"
                    )
                    subprocess.run(
                        [str(taskkill), "/PID", str(child.pid), "/T", "/F"],
                        capture_output=True,
                        check=False,
                    )
                else:
                    child.terminate()
                child.wait(timeout=20)
            resources.cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
