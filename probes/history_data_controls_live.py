"""history-data-controls 實作輪真棧實錄：產品同 digest 的暫存 Redis（tmpfs、只綁 127.0.0.1 隨機埠）＋
真 RedisBackend＋真 FastAPI 應用（不跑 lifespan，避免碰使用者層級的生命週期鎖）。
資料根放暫存目錄；雲端與 Ollama 一律假實作，不連 11434。輸出只含固定狀態字與計數。
"""

import asyncio
import base64
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [
    str(ROOT / "services/gateway/src"),
    str(ROOT / "services/gateway/tests"),
]

import httpx
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.history_controls import purge_all
from hybrid_gateway.history_redis import RedisBackend
from hybrid_gateway.models import Target

IMAGE = "redis@sha256:858f009f9709ce576febc734aa78b8f6d624b82571f9ddb6bda4377c833b3499"
LABEL = "hybrid_agent.probe=history-data-controls-live"
KEY = base64.urlsafe_b64encode(b"\3" * 32)
TARGET = Target(provider="openai", model="synthetic")


def record(name, value):
    print(f"{name}: {value}")


def docker(*args, check=True):
    result = subprocess.run(
        ["docker", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    if check and result.returncode:
        raise RuntimeError("DOCKER_PROBE_FAILED")
    return result.stdout.strip()


def aof_marker_files(name, marker):
    out = docker(
        "exec", name, "sh", "-c", f"grep -rl {marker} /data/appendonlydir || true"
    )
    return len([line for line in out.splitlines() if line])


def conversation_count(name):
    out = docker(
        "exec", name, "redis-cli", "--raw", "KEYS", "history:v1:conversation:*"
    )
    return len([line for line in out.splitlines() if line])


def digest_tree(root):
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.iterdir())
        if p.is_file()
    }


async def backend_part(backend, name):
    store = ConversationStore(backend, KEY)
    for _ in range(128):
        await store.create(TARGET)
    record("conversations_created", len(await backend.keys()))
    # 128 會話時設定鍵仍可寫（put-setting 不計會話上限）。
    state = await store.set_retention(365, 0, acknowledge=True)
    record("setting_written_at_128", state.revision == 1)
    marker = "PROBEMARKER" + uuid.uuid4().hex
    async with backend.client.client() as connection:
        await connection.set("history:v1:conversation:probe-marker", marker)
    record("aof_marker_files_before_purge", aof_marker_files(name, marker))
    result = await purge_all(backend, None)
    record("purge_result", json.dumps(result, sort_keys=True))
    record("conversations_after_purge", len(await backend.keys()))
    record("setting_kept_after_purge", (await store.retention()).days == 365)
    record("aof_marker_files_after_purge", aof_marker_files(name, marker))
    # 清掃 CAS：設定密文在清掃開始後被改，不得刪。
    c = await store.create(TARGET)
    key = store.key(c.id)
    value = await backend.read(key)
    stale_setting = (await store.retention()).raw
    await store.set_retention(None, 1, acknowledge=False)
    record(
        "sweep_delete_with_stale_setting",
        await backend.sweep_delete(key, value, stale_setting),
    )
    fresh = (await store.retention()).raw
    record(
        "sweep_delete_with_current_setting",
        await backend.sweep_delete(key, value, fresh),
    )
    record("compact_after_sweep_delete", await backend.compact())
    await backend.close()


async def app_part(backend, data_dir, name):
    store = ConversationStore(backend, KEY)
    settings = Settings(_env_file=None, data_dir=data_dir, high_risk_action="BLOCK")
    app = create_app(
        web_dist=None,
        history=store,
        settings=settings,
        ollama_transport=httpx.MockTransport(lambda request: httpx.Response(503)),
    )
    folder = settings.storage_paths.settings
    folder.mkdir(parents=True)
    (folder / "provider-controls.json").write_text('{"disabled": []}', encoding="utf-8")
    (folder / "high-risk-action.json").write_text(
        '{"high_risk_action": "LOCAL"}', encoding="utf-8"
    )
    before = digest_tree(folder)
    # 單一事件迴圈內以 ASGI 傳輸呼叫，Redis 連線池不跨迴圈；不跑 lifespan。
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 1))
    client = httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000")
    created = await client.post(
        "/v1/conversations", json={"target": TARGET.model_dump()}
    )
    record("http_create", created.status_code)
    record(
        "http_retention_get",
        json.dumps(
            (await client.get("/v1/conversations/retention")).json()["retention_days"]
        ),
    )
    masked = await client.post("/v1/conversations/export", json={"mode": "masked"})
    record(
        "http_export_masked",
        f"{masked.status_code} {masked.headers.get('content-disposition', '').split('-')[-1]}",
    )
    refused = await client.post("/v1/conversations/export", json={"mode": "original"})
    record(
        "http_export_original_unconfirmed", f"{refused.status_code} {refused.json()}"
    )
    wrong = await client.post(
        "/v1/conversations/purge", json={"confirmation": "刪除全部"}
    )
    record(
        "http_purge_wrong_phrase",
        f"{wrong.status_code} {wrong.json()} remaining={conversation_count(name)}",
    )
    purge = await client.post(
        "/v1/conversations/purge", json={"confirmation": "DELETE_ALL_CONVERSATIONS"}
    )
    record(
        "http_purge", f"{purge.status_code} {json.dumps(purge.json(), sort_keys=True)}"
    )
    record("http_list_after_purge", (await client.get("/v1/conversations")).json())
    record("settings_dir_unchanged", digest_tree(folder) == before)
    await client.aclose()
    await backend.close()


def main():
    name = "hybrid-hdc-live-" + uuid.uuid4().hex[:12]
    docker(
        "run",
        "-d",
        "--name",
        name,
        "--label",
        LABEL,
        "-p",
        "127.0.0.1::6379",
        "--tmpfs",
        "/data:rw,size=64m",
        IMAGE,
        "redis-server",
        "--appendonly",
        "yes",
        "--appendfsync",
        "always",
        "--maxmemory",
        "256mb",
        "--maxmemory-policy",
        "noeviction",
        "--aof-load-truncated",
        "no",
        "--save",
        "",
    )
    try:
        port = int(docker("port", name, "6379/tcp").splitlines()[0].rsplit(":", 1)[1])
        for _ in range(50):
            if docker("exec", name, "redis-cli", "PING", check=False) == "PONG":
                break
            time.sleep(0.1)
        record(
            "redis_version",
            docker("exec", name, "redis-cli", "INFO", "server")
            .split("redis_version:")[1]
            .split()[0],
        )
        backend = RedisBackend(port)
        asyncio.run(backend_part(backend, name))
        with tempfile.TemporaryDirectory(prefix="hdc-live-") as tmp:
            backend = RedisBackend(port)
            asyncio.run(app_part(backend, Path(tmp) / "data", name))
    finally:
        labels = json.loads(
            docker("inspect", name, "--format", "{{json .Config.Labels}}")
        )
        if labels.get("hybrid_agent.probe") == "history-data-controls-live":
            docker("rm", "-f", name)
    print("PROBE_DONE")


if __name__ == "__main__":
    main()
