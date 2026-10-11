"""真 Redis 與真 gateway 接線；只用專用合成資料，所有雲端皆為假上游。"""

import argparse
import asyncio
import json
import subprocess
import tempfile
import time
from pathlib import Path
from uuid import uuid4

import httpx
from conversation_store_probe import (
    REDIS_COMMAND,
    REDIS_IMAGE,
    Resources,
    docker,
    redis_start,
    require,
)
from cryptography.fernet import Fernet
from hybrid_gateway import egress, history_ops
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.history_redis import RedisBackend
from hybrid_gateway.providers import ProviderAnswer
from pydantic import SecretStr

COMMAND = [item if item != "64mb" else "256mb" for item in REDIS_COMMAND]


def port_for(name):
    return int(docker("port", name, "6379/tcp").stdout.strip().rsplit(":", 1)[1])


async def exercise(name, key, checks):
    backend = RedisBackend(port_for(name))
    store = ConversationStore(backend, key)
    captured = []
    classifications = []

    async def fake_provider(*args, **kwargs):
        captured.append(args[2])
        return ProviderAnswer(text="合成助手 demo@example.test", sources=[])

    egress.call_provider = fake_provider
    egress.get_secret = lambda *args, **kwargs: SecretStr("sk-" + "0" * 24)

    def local(request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(
                200,
                json={
                    "details": {"format": "gguf"},
                    "model_info": {"general.architecture": "qwen3"},
                },
            )
        body = json.loads(request.content)
        value = "本機合成回答"
        if "format" in body:
            classifications.append(True)
            value = json.dumps(
                {"injection": False, "evidence": ""}
                if "injection" in body["format"]["properties"]
                else {"level": "SAFE", "categories": [], "reason": "synthetic"}
            )
        return httpx.Response(
            200,
            json={
                "message": {"content": value},
                "done": True,
                "prompt_eval_count": 100,
            },
        )

    def app():
        return create_app(
            web_dist=None,
            history=store,
            settings=Settings(_env_file=None, high_risk_action="BLOCK"),
            ollama_transport=httpx.MockTransport(local),
        )

    application = app()
    await application.state.ollama.warmup()
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application, client=("127.0.0.1", 1)),
            base_url="http://127.0.0.1:8000",
        ) as client:
            created = await client.post(
                "/v1/conversations",
                json={"target": {"provider": "openai", "model": "synthetic"}},
            )
            require(created.status_code == 201)
            row = created.json()
            path = "/v1/conversations/" + row["id"]
            operation = {
                "request_id": str(uuid4()),
                "expected_revision": 0,
                "message": "說明彩虹",
                "target": row["target"],
            }
            first = await client.post(path + "/chat", json=operation)
            require(first.status_code == 200)
            replay = await client.post(path + "/chat", json=operation)
            require(replay.json() == first.json() and len(captured) == 1)
            checks["idempotent_no_regeneration"] = True
        await application.state.ollama.client.aclose()
        application = app()
        await application.state.ollama.warmup()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=application, client=("127.0.0.1", 1)),
            base_url="http://127.0.0.1:8000",
        ) as client:
            refreshed = await client.get(path)
            require(len(refreshed.json()["turns"]) == 1)
            checks["gateway_recreation"] = True
            operation = {
                "request_id": str(uuid4()),
                "expected_revision": refreshed.json()["revision"],
                "message": "再解釋一次",
                "target": row["target"],
            }
            second = await client.post(path + "/chat", json=operation)
            require(second.status_code == 200)
            require(
                "demo@example.test" not in captured[-1] and "說明彩虹" in captured[-1]
            )
            checks["assistant_history_remasked"] = True
            original = backend.acknowledged
            counter = [0]

            async def fail_ack(connection):
                counter[0] += 1
                if counter[0] == 2:
                    raise HistoryError()
                await original(connection)

            backend.acknowledged = fail_ack
            failed = {
                "request_id": str(uuid4()),
                "expected_revision": second.json()["revision"],
                "message": "合成故障",
                "target": row["target"],
            }
            before = len(captured)
            fault = await client.post(path + "/chat", json=failed)
            require(fault.status_code == 503 and len(captured) == before)
            checks["started_unacknowledged_zero_cloud"] = True
            backend.acknowledged = original
            store.clock = lambda: time.time() + 301
            unknown = await client.get(path)
            require(unknown.json()["turns"][-1]["status"] == "unknown")
            repeat = await client.post(path + "/chat", json=failed)
            require(
                repeat.status_code == 409
                and repeat.json()["code"] == "REQUEST_OUTCOME_UNKNOWN"
                and len(captured) == before
            )
            checks["unknown_not_replayed"] = True
        return (
            row["id"],
            len(classifications),
            round((time.perf_counter() - start) * 1000),
        )
    finally:
        await application.state.ollama.client.aclose()
        await application.state.history_backend.close()
        await backend.close()


async def recovered(name, key, cid):
    backend = RedisBackend(port_for(name))
    try:
        row = await ConversationStore(backend, key).get(cid)
        require(
            len(row.turns) == 3
            and row.turns[0].result.answer == "合成助手 demo@example.test"
        )
    finally:
        await backend.close()


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    resources = Resources()
    checks = {}
    result = {
        "synthetic_only": True,
        "cloud": "fake-only",
        "checks": checks,
        "passed": False,
    }
    try:
        volume = resources.volume("product-data")
        name = resources.container(
            "product", REDIS_IMAGE, COMMAND, volume=volume, loopback=True, hardened=True
        )
        redis_start(name)
        key = Fernet.generate_key()
        cid, count, elapsed = asyncio.run(exercise(name, key, checks))
        result.update(
            {
                "classification_calls": count,
                "api_scenario_ms": elapsed,
                "container_memory": docker(
                    "stats", "--no-stream", "--format", "{{.MemUsage}}", name
                ).stdout.strip(),
            }
        )
        docker("stop", "--time", "5", name)
        redis_start(name)
        asyncio.run(recovered(name, key, cid))
        checks["normal_restart"] = True
        docker("kill", "--signal", "KILL", name)
        redis_start(name)
        asyncio.run(recovered(name, key, cid))
        checks["sigkill"] = True
        docker("stop", "--time", "5", name)
        resources.remove_container(name)
        name = resources.container(
            "recreated",
            REDIS_IMAGE,
            COMMAND,
            volume=volume,
            loopback=True,
            hardened=True,
        )
        redis_start(name)
        asyncio.run(recovered(name, key, cid))
        checks["container_recreation"] = True
        history_ops.CONTAINER = name
        with tempfile.TemporaryDirectory(prefix="history-product-backup-") as temp:
            history_ops.cold_backup(Path(temp), 0)
            folder = next(Path(temp).glob("backup-*"))
            require(
                json.loads((folder / "metadata.json").read_text())["complete"] is True
            )
            checks["production_cold_backup"] = True
            restored = resources.volume("restored-data")
            helper = resources.container(
                "restore-helper",
                REDIS_IMAGE,
                ["sh", "-c", "sleep 300"],
                volume=restored,
            )
            docker("start", helper)
            docker("cp", str(folder / "aof"), helper + ":/data/appendonlydir")
            docker("exec", helper, "chown", "-R", "redis:redis", "/data")
            replica = resources.container(
                "restored",
                REDIS_IMAGE,
                COMMAND,
                volume=restored,
                loopback=True,
                hardened=True,
            )
            redis_start(replica)
            asyncio.run(recovered(replica, key, cid))
            checks["production_backup_restore"] = True
        result["passed"] = all(checks.values())
    except (
        AssertionError,
        RuntimeError,
        OSError,
        ValueError,
        TypeError,
        HistoryError,
        httpx.HTTPError,
        subprocess.TimeoutExpired,
    ) as error:
        result["failure_type"] = type(error).__name__
    finally:
        try:
            resources.cleanup()
            result["cleanup"] = "passed"
        except (RuntimeError, OSError, subprocess.TimeoutExpired):
            result["cleanup"] = "failed"
            result["passed"] = False
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
