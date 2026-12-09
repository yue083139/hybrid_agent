"""provider-controls 實作輪真棧實錄：真 FastAPI 應用＋真分類鏈＋真 egress 咽喉＋真檔案持久化（含 ACL）。

資料根放暫存目錄；Ollama 指向 127.0.0.1:11435（未啟動，驗證分類失敗時仍零出境），不連 11434。
雲端轉接器與金鑰一律替身（假金鑰 sk- 後接全 0），只計次不連網。不跑 lifespan（避免碰使用者層級的
生命週期鎖）；改以與 lifespan 相同的兩步（secure_directory → provider_controls.load）載入。
輸出只含固定狀態字、計數與稽核行；合成原文若出現在日誌即判紅。
執行：cd services/gateway && uv run python ../../probes/provider_controls_live.py
"""

import asyncio
import json
import logging
import sys
import tempfile
from pathlib import Path

import httpx
from pydantic import SecretStr

from hybrid_gateway import egress
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.providers import ProviderAnswer
from hybrid_gateway.storage_paths import secure_directory

MESSAGE = "合成機密代號甲乙丙"
cloud_calls = []


async def fake_call(provider, model, message, api_key, *, web_search=False, reasoning_effort=None):
    cloud_calls.append(("call", provider, web_search))
    return ProviderAnswer("合成回答", [])


async def fake_list(provider, api_key):
    cloud_calls.append(("list", provider, None))
    return ["synthetic-model"]


egress.call_provider = fake_call
egress.list_provider_models = fake_list
egress.get_secret = lambda provider, vault=None: SecretStr("sk-" + "0" * 40)


class Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def record(name, value):
    print(f"{name}: {value}")


def app_for(root: Path, *, load=True):
    settings = Settings(data_dir=root, ollama_base_url="http://127.0.0.1:11435")
    app = create_app(None, settings=settings)
    if load:
        app.state.provider_controls.load(secure_directory(settings.storage_paths.settings))
    return app, settings.storage_paths.settings / "provider-controls.json"


def client_for(app):
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1))
    return httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000")


def chat(provider):
    return {"message": MESSAGE, "target": {"provider": provider, "model": "synthetic-model"}}


async def main(root: Path):
    capture = Capture()
    logging.getLogger("hybrid_gateway").addHandler(capture)
    logging.getLogger("hybrid_gateway").setLevel(logging.INFO)

    app, path = app_for(root, load=False)
    async with client_for(app) as c:
        r = await c.post("/v1/chat", json=chat("openai"))
        record("載入前 chat openai", f"{r.status_code} {r.json().get('code')}")

    app, path = app_for(root)
    async with client_for(app) as c:
        r = await c.get("/v1/provider-controls")
        record("檔案不存在 GET", f"{r.status_code} {json.dumps(r.json(), sort_keys=True)}")
        body = {"web_search": False, "providers": {"openai": True, "gemini": False, "anthropic": True}}
        r = await c.put("/v1/provider-controls", json=body)
        record("PUT 停用 gemini、關搜尋", f"{r.status_code} cache-control={r.headers.get('cache-control')}")
        record("落盤內容", path.read_text(encoding="utf-8").strip())
        before = len(cloud_calls)
        r = await c.post("/v1/chat", json=chat("gemini"))
        record("chat gemini（分類器 11435 不可達）", f"{r.status_code} {r.json().get('code')}")
        r = await c.get("/v1/providers/gemini/models")
        record("models gemini", f"{r.status_code} {r.json().get('code')}")
        r = await c.post("/v1/providers/gemini/test")
        record("test gemini", f"{r.status_code} {r.json().get('code')}")
        record("停用者雲端呼叫次數", len(cloud_calls) - before)
        r = await c.get("/v1/providers/openai/models")
        record("models openai（啟用中，替身）", r.status_code)

    app, path = app_for(root)
    async with client_for(app) as c:
        r = await c.get("/v1/provider-controls")
        record("重啟後 GET", f"{r.status_code} {json.dumps(r.json(), sort_keys=True)}")

    path.write_text('{"version":1,"web_search":true', encoding="utf-8")
    app, path = app_for(root)
    async with client_for(app) as c:
        before = len(cloud_calls)
        r = await c.get("/v1/provider-controls")
        record("檔案損毀 GET", f"{r.status_code} {r.json().get('code')}")
        r = await c.post("/v1/chat", json=chat("openai"))
        record("檔案損毀 chat openai", f"{r.status_code} {r.json().get('code')}")
        r = await c.get("/v1/providers/openai/models")
        record("檔案損毀 models openai", f"{r.status_code} {r.json().get('code')}")
        record("損毀期間雲端呼叫次數", len(cloud_calls) - before)
        body = {"web_search": True, "providers": {"openai": True, "gemini": True, "anthropic": True}}
        r = await c.put("/v1/provider-controls", json=body)
        record("損毀後 PUT 重存", r.status_code)
        r = await c.get("/v1/provider-controls")
        record("重存後 GET", f"{r.status_code} {json.dumps(r.json(), sort_keys=True)}")

    audit = [
        line for line in capture.lines if "code=PROVIDER" in line or line.startswith("provider_controls")
    ]
    for line in audit:
        print(f"稽核行: {line}")
    leaked = any(MESSAGE in line or "sk-000" in line for line in capture.lines)
    record("日誌含合成原文或假金鑰", leaked)
    return not leaked


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="pc-live-") as folder:
        ok = asyncio.run(main(Path(folder) / "data"))
    sys.exit(0 if ok else 1)
