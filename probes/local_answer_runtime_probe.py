"""本地長回答真棧；僅合成問題與隨機 Redis 命名空間。"""
import asyncio
import json
import tempfile
import time
from pathlib import Path
from uuid import uuid4

import httpx
from cryptography.fernet import Fernet

from hybrid_gateway import egress, history_redis
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.history_redis import RedisBackend

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "probe:local-answer:" + str(uuid4()) + ":"
CANONICAL = "history:v1:conversation:"


class ProbeBackend(RedisBackend):
    writes = 0

    async def keys(self):
        async with self.client.client() as connection:
            await self.check(connection)
            return [key.decode().replace(PREFIX, CANONICAL, 1) async for key in connection.scan_iter(match=PREFIX + "*")]

    async def read(self, key):
        return await super().read(key.replace(CANONICAL, PREFIX, 1))

    async def write(self, key, value, expected, *, snapshot=None):
        self.writes += 1
        mapped = None if snapshot is None else {k.replace(CANONICAL, PREFIX, 1): v for k, v in snapshot.items()}
        return await super().write(key.replace(CANONICAL, PREFIX, 1), value, expected, snapshot=mapped)


async def probe():
    history_redis.CAS = history_redis.CAS.replace(CANONICAL, PREFIX)
    backend = ProbeBackend()
    store = ConversationStore(backend, Fernet.generate_key())
    calls = []

    async def forbidden_cloud(*args, **kwargs):
        calls.append(1)
        raise AssertionError("本探針禁止雲端")

    egress.call_provider = forbidden_cloud
    with tempfile.TemporaryDirectory(dir=ROOT / ".tmp") as directory:
        tmp = Path(directory)
        vault = object()
        app = create_app(web_dist=None, history=store, vault=vault, settings=Settings(
            _env_file=None, data_dir=tmp, ollama_base_url="http://127.0.0.1:11434", high_risk_action="LOCAL"
        ))
        target = {"provider": "ollama", "model": "qwen3:4b"}
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:8000", timeout=None) as client:
                row = (await client.post("/v1/conversations", json={"target": target})).json()
                path = "/v1/conversations/" + row["id"]
                start = time.perf_counter()
                response = await client.post(path + "/chat", json={
                    "request_id": str(uuid4()), "expected_revision": 0, "target": target,
                    "message": "請用繁體中文完整介紹快取的原理、優缺點、失效策略與實際應用，至少列出十種應用情境，每種附具體範例，回答約 2500 字。這是本機合成診斷測試。",
                })
                elapsed = time.perf_counter() - start
                assert response.status_code == 200, response.status_code
                result = response.json()["turn"]["result"]
                restored = (await client.get(path)).json()
                assert result["route"] == "LOCAL" and result["answer"]
                assert restored["turns"][-1]["result"]["answer"] == result["answer"]
                assert calls == []
                print(json.dumps({"elapsed_seconds": round(elapsed, 3), "route": result["route"], "reason_code": result["reason_code"], "answer_characters": len(result["answer"]), "saved_status": restored["turns"][-1]["status"], "revision": restored["revision"], "durable_writes": backend.writes, "cloud_calls": len(calls)}, ensure_ascii=False), flush=True)
        finally:
            keys = await store.backend.keys()
            for key in keys:
                await backend.client.delete(key.replace(CANONICAL, PREFIX, 1))
            await backend.close()
            await app.state.history_backend.close()
            await app.state.ollama.client.aclose()


asyncio.run(probe())
