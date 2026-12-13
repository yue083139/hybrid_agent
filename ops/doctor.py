"""以唯讀方式檢查開發與門禁工作流的必要環境。"""

import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILES = ("dev", "gate-pr", "gate-eval")


def env_value(key, default, root=ROOT):
    """與 gateway 同序：環境變數 > 倉庫根目錄 .env > 預設。doctor 跑在系統 Python、未必有 python-dotenv，
    此處只照 dotenv 的常見寫法解析：`export ` 前綴、引號、未加引號值的「空白＋#」行尾註解；不展開變數。"""
    if key in os.environ:
        return os.environ[key]
    try:
        lines = (root / ".env").read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return default
    value = default
    for line in lines:
        name, sep, raw = line.strip().removeprefix("export ").partition("=")
        if not sep or name.strip() != key or name.lstrip().startswith("#"):
            continue
        raw = raw.strip()
        if raw[:1] in {"'", '"'} and raw[:1] in raw[1:]:
            value = raw[1 : raw.index(raw[0], 1)]
        else:
            value = raw.split(" #", 1)[0].split("\t#", 1)[0].strip()
    return value


def check_temp_directory():
    path = None
    try:
        path = Path(tempfile.mkdtemp(prefix="hybrid-doctor-"))
        probe = path / "probe"
        probe.write_bytes(b"ok")
        if probe.read_bytes() != b"ok":
            return False
        probe.unlink()
        path.rmdir()
        return True
    except OSError:
        return False
    finally:
        if path is not None:
            try:
                if path.exists():
                    for child in path.iterdir():
                        child.unlink()
                    path.rmdir()
            except OSError:
                pass


def ollama_status():
    url = env_value("HYBRID_OLLAMA_BASE_URL", "http://localhost:11434")
    # Only loopback HTTP without credentials is safe to query from this diagnostic.
    from urllib.parse import urlsplit

    try:
        parsed = urlsplit(url)
        if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
            return "UNSAFE"
        if (
            parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            return "UNSAFE"
        port = parsed.port or 11434
        host = "[::1]" if parsed.hostname == "::1" else "127.0.0.1"
        endpoint = f"http://{host}:{port}/api/status"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(endpoint, timeout=1) as response:
            import json

            data = json.loads(response.read(65536))
        cloud = data.get("cloud") if isinstance(data, dict) else None
        return "SAFE" if isinstance(cloud, dict) and cloud.get("disabled") is True else "UNSAFE"
    except urllib.error.HTTPError:
        return "UNSAFE"
    except ValueError:
        return "UNSAFE"
    except (OSError, urllib.error.URLError):
        return "UNAVAILABLE"


def pinned_openspec(root=ROOT):
    """CI 釘的 openspec 版本是唯一來源；版本不同時 --strict 判定會漂移（1.6.0 綠、2.x 紅）。"""
    import re

    try:
        text = (root / ".github/workflows/gate-pr.yml").read_text(encoding="utf-8")
    except OSError:
        return None
    match = re.search(r"@fission-ai/openspec@(\d+\.\d+\.\d+)", text)
    return match.group(1) if match else None


def check_openspec(root=ROOT):
    pinned = pinned_openspec(root)
    package = f"@fission-ai/openspec@{pinned}" if pinned else "@fission-ai/openspec"
    install = f"npm install -g {package}"
    command = shutil.which("openspec")
    if command is None:
        return False, f"請安裝 OpenSpec CLI：{install}"
    if pinned is None:
        return True, ""
    try:
        result = subprocess.run(
            [command, "--version"], capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return False, f"無法執行 openspec --version；請重裝：{install}"
    found = result.stdout.strip()
    if found != pinned:
        found = found or "未知"
        hint = f"OpenSpec CLI 版本 {found} 與 CI 釘的 {pinned} 不同，門禁結果會不一致"
        return False, f"{hint}；請執行：{install}"
    return True, ""


def check_item(name, profile, *, root=ROOT):
    if name == "Python 3.12+":
        return (python_312_available(), "請透過 uv 安裝或選用 Python 3.12。")
    if name == "OpenSpec CLI":
        return check_openspec(root)
    commands = {"uv": "uv", "Node.js": "node", "npm": "npm"}
    if name in commands:
        command = commands[name]
        return (shutil.which(command) is not None, f"請安裝 {command} 並加入 PATH。")
    if name == "uv 快取":
        try:
            writable = check_writable(uv_cache_directory())
        except (OSError, TypeError, ValueError):
            writable = False
        return (writable, "請確認 uv 快取目錄可寫，或設定 UV_CACHE_DIR。")
    if name == "前端依賴":
        required = (
            root / "apps/web/node_modules/vite/bin/vite.js",
            root / "apps/web/node_modules/typescript/bin/tsc",
        )
        return (all(path.is_file() for path in required), "請執行 make web-install。")
    if name == "Python 暫存目錄":
        return (check_temp_directory(), "請確認系統暫存目錄可建立、寫入及清理檔案。")
    if name == "Redis 或 Docker":
        try:
            port = int(env_value("HYBRID_HISTORY_REDIS_PORT", "16379", root))
        except ValueError:
            return False, "請設定 1024～65535 的會話 Redis 埠。"
        if not 1024 <= port <= 65535:
            return False, "請設定 1024～65535 的會話 Redis 埠。"
        reachable, valid = redis_ping(port)
        if valid:
            return True, ""
        if reachable:
            return False, "預設會話 Redis 埠有服務回應但不是可用 Redis；請檢查該本機服務。"
        if port != 16379 or shutil.which("docker") is None:
            return False, "請啟動會話 Redis，或在預設埠安裝並啟動 Docker。"
        try:
            result = subprocess.run(["docker", "info"], capture_output=True, timeout=3, check=False)
            return (result.returncode == 0, "請啟動 Docker Desktop 與其 daemon。")
        except (OSError, subprocess.TimeoutExpired):
            return False, "請啟動 Docker Desktop 與其 daemon。"
    if name == "Ollama":
        status = ollama_status()
        if status == "SAFE":
            return True, ""
        if profile == "dev" and status == "UNAVAILABLE" and ollama_launcher_readable():
            return True, ""
        if status == "UNSAFE":
            return False, "請停用既有 Ollama 的雲端功能後重試。"
        return False, "請安裝 Ollama，或啟動已停用雲端功能的本機服務。"
    return True, ""


def redis_ping(port):
    import socket

    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3) as connection:
            connection.settimeout(0.3)
            connection.sendall(b"*1\r\n$4\r\nPING\r\n")
            return True, connection.recv(64) == b"+PONG\r\n"
    except OSError:
        return False, False


def check_writable(directory):
    try:
        directory = Path(directory)
        parent = directory
        while not parent.exists() and parent != parent.parent:
            parent = parent.parent
    except OSError:
        return False
    probe = None
    try:
        probe = Path(tempfile.mkdtemp(prefix="hybrid-doctor-cache-", dir=parent))
        return True
    except OSError:
        return False
    finally:
        if probe is not None:
            try:
                probe.rmdir()
            except OSError:
                pass


def uv_cache_directory():
    configured = os.environ.get("UV_CACHE_DIR")
    if configured:
        return Path(configured)
    if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "uv" / "cache"
    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "uv"


def python_312_available():
    uv = shutil.which("uv")
    if uv is None:
        return sys.version_info >= (3, 12)
    try:
        with tempfile.TemporaryDirectory(prefix="hybrid-doctor-uv-") as cache:
            env = {**os.environ, "UV_CACHE_DIR": cache}
            result = subprocess.run(
                [uv, "python", "find", "3.12"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
                check=False,
                env=env,
            )
            return result.returncode == 0 and bool(result.stdout.strip())
    except (OSError, subprocess.TimeoutExpired):
        return False


def ollama_launcher_readable():
    executable = shutil.which("ollama")
    if executable is None and os.name == "nt":
        candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe"
        executable = str(candidate)
    if executable is None:
        return False
    try:
        with Path(executable).open("rb") as stream:
            stream.read(1)
        return True
    except OSError:
        return False


def items_for(profile):
    if profile == "dev":
        return (
            "Python 3.12+", "uv", "uv 快取", "Node.js", "前端依賴",
            "Redis 或 Docker", "Python 暫存目錄", "Ollama",
        )
    if profile == "gate-pr":
        return ("Python 3.12+", "uv", "npm", "OpenSpec CLI")
    return ("Python 3.12+", "uv", "Ollama")


def run_profile(profile, *, root=ROOT):
    print(f"環境診斷：{profile}")
    failed = False
    for name in items_for(profile):
        ok, repair = check_item(name, profile, root=root)
        print(f"  {'通過' if ok else '阻塞'}｜{name}" + (f"｜{repair}" if not ok and repair else ""))
        failed = failed or not ok
    return 1 if failed else 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    profiles = args if args else list(PROFILES)
    if any(profile not in PROFILES for profile in profiles):
        print("用法：python ops/doctor.py [dev|gate-pr|gate-eval]")
        return 2
    return max(run_profile(profile) for profile in profiles)


def preflight():
    return main(["dev"])


if __name__ == "__main__":
    raise SystemExit(main())
