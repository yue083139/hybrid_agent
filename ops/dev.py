"""開發啟動先備妥本機模型；只清理本次建立的服務程序。"""

import asyncio
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from hybrid_gateway.config import get_settings
from hybrid_gateway.ollama_client import OllamaClient

ROOT = Path(__file__).resolve().parents[1]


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
    def __init__(self, settings, *, client=None):
        self.settings = settings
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
            "OLLAMA_CONTEXT_LENGTH": "16384",
            "OLLAMA_KV_CACHE_TYPE": "f16",
        }
        self.process = subprocess.Popen(  # noqa: S603
            [ollama_executable(), "serve"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            start_new_session=os.name != "nt",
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
        model = self.settings.ollama_classifier_model
        normalized = model if ":" in model else model + ":latest"
        if not any(isinstance(item, dict) and item.get("name") in {model, normalized} for item in tags):
            self.pull()
        metadata = self.request("/api/show", {"model": model})
        if (
            metadata.get("remote_host")
            or metadata.get("remote_model")
            or not isinstance(metadata.get("details"), dict)
            or metadata["details"].get("format") != "gguf"
            or not isinstance(metadata.get("model_info"), dict)
            or not metadata["model_info"]
        ):
            raise DevFailure("分類模型不是可驗證的本地 GGUF 模型。")
        print("預載分類模型並驗證分類器，首次載入可能需要數分鐘…", flush=True)
        loaded = self.request(
            "/api/generate",
            {
                "model": model,
                "prompt": "",
                "stream": False,
                "keep_alive": -1,
                "options": {"num_ctx": 16384},
            },
            timeout=180,
        )
        if loaded.get("done") is not True or not verify_classifier(self.settings):
            raise DevFailure("分類器預熱未通過，gateway 尚未啟動。")
        print("本機分類器已就緒，啟動 gateway。", flush=True)

    def close(self):
        self.client.close()
        if self.process is not None:
            stop_owned_process(self.process)


def stop_owned_process(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        # 只終止本次建立的程序樹，涵蓋 reload 及模型 runner 子程序。
        executable = Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/taskkill.exe"
        subprocess.run(  # noqa: S603
            [str(executable), "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            process.kill()
        else:
            os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=10)


def main():
    boot = None
    gateway = None
    try:
        settings = get_settings()
        boot = Bootstrap(settings)
        boot.prepare()
        gateway = subprocess.Popen(  # noqa: S603
            [
                sys.executable,
                "-m",
                "uvicorn",
                "hybrid_gateway.app:app",
                "--reload",
                "--host",
                "127.0.0.1",
                "--port",
                str(settings.gateway_port),
            ],
            cwd=ROOT / "services/gateway",
            start_new_session=os.name != "nt",
        )
        return gateway.wait()
    except KeyboardInterrupt:
        return 130
    except DevFailure as error:
        print(str(error), flush=True)
        return 1
    except Exception:
        print("開發啟動失敗；請檢查本機 Ollama、模型與 gateway 設定。", flush=True)
        return 1
    finally:
        try:
            if gateway is not None:
                stop_owned_process(gateway)
        finally:
            if boot is not None:
                boot.close()


if __name__ == "__main__":
    raise SystemExit(main())
