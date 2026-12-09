"""開發啟動先備妥本機模型；只清理本次建立的服務程序。"""

import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from hybrid_gateway.config import get_settings
from hybrid_gateway.history_redis import RedisBackend
from hybrid_gateway.ollama_client import CLASSIFIER_NUM_CTX, KEEP_ALIVE, OllamaClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ops"))
import device_fit  # noqa: E402
from doctor import preflight  # noqa: E402
from process_group import spawn_owned  # noqa: E402


class DevFailure(Exception):
    pass


def ollama_executable():
    executable = shutil.which("ollama")
    if executable is None and os.name == "nt":
        candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe"
        if candidate.is_file():
            executable = str(candidate)
    if executable is None:
        raise DevFailure("找不到 Ollama，請先安裝後重新執行 make dev。")
    return executable


def verify_classifier(settings):
    async def check():
        client = OllamaClient(settings.ollama_base_url, settings.ollama_classifier_model)
        try:
            await client.warmup()
            return client.ready
        finally:
            await client.client.aclose()

    return asyncio.run(check())


class Bootstrap:
    def __init__(self, settings, *, client=None, cache_path=None):
        self.settings = settings
        self.cache_path = cache_path
        url = urlsplit(settings.ollama_base_url)
        if (
            url.scheme != "http"
            or url.hostname not in {"localhost", "127.0.0.1", "::1"}
            or url.username
            or url.password
            or url.path not in {"", "/"}
            or url.query
            or url.fragment
        ):
            raise DevFailure("Ollama 位址必須為無帳密的本機 HTTP 端點。")
        try:
            port = url.port or 11434
        except ValueError:
            raise DevFailure("Ollama 埠設定無效。") from None
        host = "[::1]" if url.hostname == "::1" else "127.0.0.1"
        self.host = f"{host}:{port}"
        self.process = None
        self.client = client or httpx.Client(
            base_url=settings.ollama_base_url,
            timeout=3,
            trust_env=False,
            follow_redirects=False,
        )
        # 注入測試 transport 時亦固定同一服務端點。
        self.client.base_url = settings.ollama_base_url

    def request(self, path, payload=None, *, timeout=3):
        response = (
            self.client.get(path, timeout=timeout)
            if payload is None
            else self.client.post(
                path,
                json=payload,
                timeout=timeout,
            )
        )
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict):
            raise DevFailure("Ollama 回覆無法驗證。")
        return result

    def start(self):
        env = {
            **os.environ,
            "OLLAMA_NO_CLOUD": "1",
            "OLLAMA_HOST": self.host,
            "OLLAMA_CONTEXT_LENGTH": str(CLASSIFIER_NUM_CTX),
            "OLLAMA_KV_CACHE_TYPE": "f16",
        }
        self.process = spawn_owned(
            [ollama_executable(), "serve"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise DevFailure("Ollama 啟動失敗，請檢查服務埠與本機安裝。")
            try:
                self.request("/api/version")
                return
            except (httpx.ConnectError, httpx.TimeoutException):
                time.sleep(0.25)
        raise DevFailure("Ollama 啟動逾時，gateway 尚未啟動。")

    def pull(self):
        print("首次使用此模型，正在下載；模型檔會保留供下次啟動。", flush=True)
        succeeded = False
        last_percent = -1
        deadline = time.monotonic() + 1800
        with self.client.stream(
            "POST",
            "/api/pull",
            json={
                "model": self.settings.ollama_classifier_model,
                "stream": True,
            },
            timeout=60,
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                if time.monotonic() > deadline:
                    raise DevFailure("模型下載逾時，請檢查網路後重試。")
                if not line:
                    continue
                item = json.loads(line)
                if not isinstance(item, dict) or "error" in item:
                    raise DevFailure("模型下載失敗，請檢查網路與模型設定後重試。")
                succeeded = succeeded or item.get("status") == "success"
                total, completed = item.get("total"), item.get("completed")
                if type(total) is int and total > 0 and type(completed) is int:
                    percent = min(100, completed * 100 // total)
                    if percent // 10 > last_percent // 10:
                        print(f"模型下載進度：{percent}%", flush=True)
                        last_percent = percent
        if not succeeded:
            raise DevFailure("模型下載未確認成功，gateway 尚未啟動。")

    def prepare(self):
        print("檢查本機 Ollama 與分類模型…", flush=True)
        try:
            self.request("/api/version")
        except httpx.ConnectError:
            print("啟動本機 Ollama（雲端功能停用）…", flush=True)
            self.start()
        status = self.request("/api/status")
        if not isinstance(status.get("cloud"), dict) or status["cloud"].get("disabled") is not True:
            raise DevFailure("現有 Ollama 未停用雲端；請退出 Ollama 應用程式後重新執行 make dev。")
        tags = self.request("/api/tags").get("models")
        if not isinstance(tags, list):
            raise DevFailure("無法確認本機模型清單。")
        # 此後預載、驗證、下載、gateway 與重啟一律讀同一份設定物件（D4 第 6 步）。
        self.settings = self.settings.model_copy(
            update={"ollama_classifier_model": self.select(tags)}
        )
        model = self.settings.ollama_classifier_model
        if not installed(tags, model):
            self.pull()
        if not device_fit.local_gguf(self.request("/api/show", {"model": model})):
            raise DevFailure("分類模型不是可驗證的本地 GGUF 模型。")
        print("預載分類模型並驗證分類器，首次載入可能需要數分鐘…", flush=True)
        loaded = self.request(
            "/api/generate",
            {
                "model": model,
                "prompt": "",
                "stream": False,
                "keep_alive": KEEP_ALIVE,
                "options": {"num_ctx": CLASSIFIER_NUM_CTX},
            },
            timeout=180,
        )
        if loaded.get("done") is not True or not verify_classifier(self.settings):
            raise DevFailure("分類器預熱未通過，gateway 尚未啟動。")
        print("本機分類器已就緒，啟動 gateway。", flush=True)
        return self.settings

    def select(self, tags):
        """明示照用；否則採推薦；無推薦時已安裝的設定模型沿用，未安裝則停止、不下載。"""
        print("依本機裝置量測候選分類模型（已量過者讀快取）…", flush=True)
        gpu = device_fit.read_gpu()
        ratio = device_fit.read_ratio(self.settings.data_dir)
        cache = self.cache_path or device_fit.CACHE_PATH
        configured = self.settings.ollama_classifier_model
        explicit = "ollama_classifier_model" in self.settings.model_fields_set
        budget = gpu[1] * device_fit.MIB * ratio if gpu[1] is not None else None
        measurements = device_fit.survey(
            self.request, tags, gpu, cache, budget_bytes=budget, keep=configured if explicit else None
        )
        recommended, slow = device_fit.recommend(measurements, gpu[1], ratio)
        if explicit:
            chosen = measurements.get(configured)
            if chosen is not None and not device_fit.fits(chosen, gpu[1], ratio):
                print(
                    f"明示的分類模型 {configured} 超出顯卡預算（預算比例 {ratio}），"
                    "可能使電腦卡頓；可改用推薦模型或在設定頁調高比例。",
                    flush=True,
                )
            return configured
        if recommended is not None:
            m = measurements[recommended]
            print(
                f"依裝置推薦使用 {recommended}（VRAM {m.size_vram / device_fit.GIB:.2f} GiB／"
                f"熱機 {m.warm:.2f} 秒，預算比例 {ratio}）；準確度可能低於較大模型，"
                "被擋下的訊息仍可由你決定處置。",
                flush=True,
            )
            if slow:
                print("此裝置可能偏慢。", flush=True)
            return recommended
        if installed(tags, configured):
            print(f"未能量得可推薦的候選，沿用設定的分類模型 {configured}。", flush=True)
            return configured
        raise DevFailure(
            "沒有可用的本機分類模型，請以 ollama pull 安裝或明示 HYBRID_OLLAMA_CLASSIFIER_MODEL。"
        )

    def close(self):
        self.client.close()
        if self.process is not None:
            stop_owned_process(self.process)


def installed(tags, model):
    normalized = model if ":" in model else model + ":latest"
    return any(isinstance(item, dict) and item.get("name") in {model, normalized} for item in tags)


def stop_owned_process(process):
    process.close()


def port_open(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


def check_ports(settings):
    if not 1024 <= settings.gateway_port <= 65535 or settings.gateway_port == 5173:
        raise DevFailure("gateway 埠必須介於 1024～65535 且不同於前端 5173。")
    for port in {settings.gateway_port, 5173}:
        try:
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", port))
        except OSError:
            raise DevFailure(f"本機服務埠 {port} 已占用，請先停止原服務再執行 make dev。") from None


def run_checked(command, message, *, cwd=ROOT, timeout=120):
    process = spawn_owned(command, cwd=cwd)
    try:
        if process.wait(timeout=timeout) != 0:
            raise DevFailure(message)
    except subprocess.TimeoutExpired:
        raise DevFailure(message) from None
    finally:
        process.close()


def frontend_command(*args):
    node = shutil.which("node")
    vite = ROOT / "apps/web/node_modules/vite/bin/vite.js"
    if node is None or not vite.is_file():
        raise DevFailure("前端依賴未備妥，請安裝 Node 並執行 make web-install。")
    return [node, str(vite), *args]


def build_web():
    command = frontend_command("build")
    tsc = ROOT / "apps/web/node_modules/typescript/bin/tsc"
    if not tsc.is_file():
        raise DevFailure("前端依賴未備妥，請先執行 make web-install。")
    print("建置目前前端，更新 gateway 靜態畫面…", flush=True)
    run_checked([command[0], str(tsc), "-b"], "前端型別檢查失敗，尚未啟動全棧。", cwd=ROOT / "apps/web")
    run_checked(command, "前端建置失敗，尚未啟動全棧。", cwd=ROOT / "apps/web")


def verify_history(settings):
    async def check():
        backend = RedisBackend(settings.history_redis_port)
        try:
            await backend.keys()
            return True
        except Exception:
            return False
        finally:
            await backend.close()

    return asyncio.run(check())


def ensure_history(settings):
    if not port_open(settings.history_redis_port):
        if settings.history_redis_port != 16379:
            raise DevFailure("自訂會話 Redis 埠尚未啟動，請先備妥對應的本機服務。")
        docker = shutil.which("docker")
        if docker is None:
            raise DevFailure("會話 Redis 尚未啟動，請先安裝並啟動 Docker。")
        print("啟動本機持久會話 Redis（保留既有資料）…", flush=True)
        run_checked(
            [docker, "compose", "-f", str(ROOT / "ops/history-compose.yaml"), "up", "-d"],
            "會話 Redis 啟動失敗，請檢查 Docker。",
            timeout=180,
        )
        deadline = time.monotonic() + 15
        while not port_open(settings.history_redis_port) and time.monotonic() < deadline:
            time.sleep(0.25)
    if not verify_history(settings):
        raise DevFailure("會話 Redis 無法通過安全及持久化檢查，尚未啟動全棧。")


def development_env(settings):
    origins = [settings.allowed_origins, "http://127.0.0.1:5173", "http://localhost:5173"]
    return {
        **os.environ,
        "HYBRID_ALLOWED_ORIGINS": ",".join(value for value in origins if value),
        "HYBRID_GATEWAY_PORT": str(settings.gateway_port),
        "HYBRID_DEV_GATEWAY_PORT": str(settings.gateway_port),
        # 起棧選定的分類模型；重啟沿用，不回落到 .env 或預設值。
        "HYBRID_OLLAMA_CLASSIFIER_MODEL": settings.ollama_classifier_model,
    }


def wait_http(process, url, *, peer=None, timeout=120):
    deadline = time.monotonic() + timeout
    with httpx.Client(timeout=2, trust_env=False, follow_redirects=False) as client:
        while time.monotonic() < deadline:
            if process.poll() is not None or peer is not None and peer.poll() is not None:
                raise DevFailure("開發服務提前退出，未確認全棧就緒。")
            try:
                if client.get(url).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
    raise DevFailure("開發服務就緒逾時，請檢查本機依賴。")


def check_local_routes(client):
    for path in ("/healthz", "/readyz", "/v1/settings", "/v1/keys", "/v1/conversations"):
        response = client.get(path)
        if response.status_code != 200:
            if path in {"/v1/keys", "/v1/conversations"}:
                raise DevFailure(
                    "安全儲存不可用；請停止所有 gateway，依 docs/secure-storage-operations.md "
                    "確認初始化或移轉，再執行 make dev。"
                )
            raise DevFailure("本機 API 尚未就緒，未確認全棧啟動完成。")


def source_state():
    state = {}
    for path in (ROOT / "services/gateway/src").rglob("*.py"):
        try:
            state[str(path)] = path.stat().st_mtime_ns
        except FileNotFoundError:
            # 編輯器的原子替換可能剛移除舊檔；下一次輪詢會看見新檔。
            continue
    return state


class GatewayReloader:
    """完整關閉原生命週期後重開，避免 Windows console 訊號重載卡住。"""

    def __init__(self, settings):
        self.settings = settings
        self.state = source_state()
        self.command = [
            sys.executable, "-m", "uvicorn", "hybrid_gateway.app:app",
            "--host", "127.0.0.1", "--port", str(settings.gateway_port),
        ]
        self.process = self.start()

    def start(self):
        # -B 只禁止寫入、不禁止讀舊 .pyc；獨立空位置才能避開同秒等長快取。
        cache = Path(tempfile.gettempdir()) / ("hybrid-dev-bytecode-" + uuid4().hex)
        command = [self.command[0], "-B", "-X", f"pycache_prefix={cache}", *self.command[1:]]
        return spawn_owned(
            command, cwd=ROOT / "services/gateway", env=development_env(self.settings)
        )

    def poll(self):
        code = self.process.poll()
        if code is not None:
            return code
        current = source_state()
        if current != self.state:
            print("後端原碼已更新，重啟本次 gateway…", flush=True)
            self.state = current
            self.process.close()
            self.process = self.start()
            base = f"http://127.0.0.1:{self.settings.gateway_port}"
            wait_http(self.process, base + "/readyz")
            with httpx.Client(base_url=base, timeout=10, trust_env=False) as client:
                check_local_routes(client)
            print("後端已重載，安全儲存及會話已就緒。", flush=True)
        return self.process.poll()

    def close(self):
        self.process.close()


def supervise(gateway, frontend):
    while True:
        for name, process in (("gateway", gateway), ("前端", frontend)):
            code = process.poll()
            if code is not None:
                print(f"{name} 已退出，停止本次全棧開發服務。", flush=True)
                return code if code != 0 else 1
        time.sleep(0.25)


def main():
    boot = None
    gateway = None
    frontend = None
    try:
        if preflight() != 0:
            return 1
        settings = get_settings()
        check_ports(settings)
        build_web()
        ensure_history(settings)
        boot = Bootstrap(settings)
        settings = boot.prepare()
        gateway = GatewayReloader(settings)
        wait_http(gateway, f"http://127.0.0.1:{settings.gateway_port}/readyz")
        frontend = spawn_owned(frontend_command(), cwd=ROOT / "apps/web", env=development_env(settings))
        wait_http(frontend, "http://127.0.0.1:5173/", peer=gateway, timeout=30)
        with httpx.Client(
            base_url="http://127.0.0.1:5173",
            headers={"Origin": "http://127.0.0.1:5173"},
            timeout=10,
            trust_env=False,
        ) as client:
            check_local_routes(client)
        print("全棧已就緒：http://127.0.0.1:5173（前端熱更新／後端自動重載）", flush=True)
        return supervise(gateway, frontend)
    except KeyboardInterrupt:
        return 130
    except DevFailure as error:
        print(str(error), flush=True)
        return 1
    except Exception:
        print("全棧啟動失敗；請檢查前端依賴、Docker、Ollama 與安全儲存設定。", flush=True)
        return 1
    finally:
        try:
            if frontend is not None:
                stop_owned_process(frontend)
        finally:
            try:
                if gateway is not None:
                    stop_owned_process(gateway)
            finally:
                if boot is not None:
                    boot.close()


if __name__ == "__main__":
    raise SystemExit(main())
