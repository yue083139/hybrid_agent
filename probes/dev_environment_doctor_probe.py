"""蒐集本機環境診斷提案所需的合成／非敏感前置狀態。"""

from __future__ import annotations

import os
import re
import shutil
import socket
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def available(command: str) -> bool:
    return shutil.which(command) is not None


def ollama_launcher_status() -> str:
    if available("ollama"):
        executable = shutil.which("ollama")
        try:
            with Path(executable).open("rb") as stream:
                stream.read(1)
        except OSError:
            return "UNREADABLE"
        return "READABLE"
    if os.name == "nt":
        candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe"
        try:
            with candidate.open("rb") as stream:
                stream.read(1)
        except FileNotFoundError:
            return "MISSING"
        except OSError:
            return "UNREADABLE"
        return "READABLE"
    return "MISSING"


def port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.25):
            return True
    except OSError:
        return False


def ollama_cloud_disabled() -> bool | None:
    request = urllib.request.Request("http://127.0.0.1:11434/api/status", method="GET")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=1) as response:
            import json

            payload = json.loads(response.read())
    except (OSError, urllib.error.URLError, ValueError):
        return None
    cloud = payload.get("cloud") if isinstance(payload, dict) else None
    if isinstance(cloud, dict) and isinstance(cloud.get("disabled"), bool):
        return cloud["disabled"]
    return None


def tempfile_write_cleanup() -> bool:
    try:
        with tempfile.TemporaryDirectory(prefix="hybrid-doctor-probe-") as directory:
            target = Path(directory) / "probe.txt"
            target.write_text("synthetic", encoding="utf-8")
            return target.read_text(encoding="utf-8") == "synthetic"
    except OSError:
        return False


def uv_python312_status() -> str:
    if not available("uv"):
        return "MISSING"
    try:
        with tempfile.TemporaryDirectory(prefix="hybrid-uv-probe-") as cache:
            env = {**os.environ, "UV_CACHE_DIR": cache}
            result = subprocess.run(
                ["uv", "python", "find", "3.12"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
                env=env,
            )
    except (OSError, subprocess.TimeoutExpired):
        return "ERROR"
    if result.returncode == 0:
        return "AVAILABLE"
    match = re.search(r"os error (\d+)", result.stderr or "", re.IGNORECASE)
    return f"ERROR_{match.group(1)}" if match else "ERROR"


def uv_cache_status() -> str:
    configured = os.environ.get("UV_CACHE_DIR")
    if configured:
        cache = Path(configured)
    elif os.name == "nt":
        cache = Path(os.environ.get("LOCALAPPDATA", "")) / "uv/cache"
    else:
        cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "uv"
    try:
        if cache.exists() and not cache.is_dir():
            return "PATH_CONFLICT"
        target = cache if cache.is_dir() else cache.parent
        with tempfile.TemporaryDirectory(prefix="hybrid-uv-cache-probe-", dir=target):
            pass
    except OSError:
        return "UNWRITABLE"
    return "WRITABLE"


def docker_daemon_status() -> str:
    if not available("docker"):
        return "MISSING_CLI"
    try:
        result = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "UNAVAILABLE"
    return "READY" if result.returncode == 0 else "UNAVAILABLE"


def main() -> None:
    print(f"dev.uv={'AVAILABLE' if available('uv') else 'MISSING'}")
    print(f"dev.uv_cache={uv_cache_status()}")
    print(f"dev.uv_python_3_12={uv_python312_status()}")
    print(f"dev.node={'AVAILABLE' if available('node') else 'MISSING'}")
    print(f"dev.vite={'AVAILABLE' if (ROOT / 'apps/web/node_modules/vite/bin/vite.js').is_file() else 'MISSING'}")
    print(
        "dev.typescript="
        f"{'AVAILABLE' if (ROOT / 'apps/web/node_modules/typescript/bin/tsc').is_file() else 'MISSING'}"
    )
    redis_ready = port_open(16379)
    docker_ready = available("docker")
    print(f"dev.redis_default_port={'LISTENING' if redis_ready else 'UNAVAILABLE'}")
    print(f"dev.docker={'AVAILABLE' if docker_ready else 'MISSING'}")
    print(f"dev.docker_daemon={docker_daemon_status()}")
    ollama_safe = ollama_cloud_disabled()
    print(
        "dev.ollama_service="
        f"{'SAFE' if ollama_safe is True else 'UNSAFE' if ollama_safe is False else 'UNAVAILABLE'}"
    )
    print(f"dev.ollama_launcher={ollama_launcher_status()}")
    print(f"gate_pr.npm={'AVAILABLE' if available('npm') else 'MISSING'}")
    print(f"gate_pr.openspec={'AVAILABLE' if available('openspec') else 'MISSING'}")
    print(f"gate_eval.ollama_service={'SAFE' if ollama_safe is True else 'UNSAFE' if ollama_safe is False else 'UNAVAILABLE'}")
    print(f"tempfile_write_cleanup={'PASS' if tempfile_write_cleanup() else 'FAIL'}")


if __name__ == "__main__":
    main()
