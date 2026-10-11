"""合成 OS 憑證、真 Redis 與 gateway 子程序；不存取正式資料。"""

import argparse
import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from uuid import uuid4

import httpx
import keyring
import uvicorn
from conversation_store_probe import (
    REDIS_COMMAND,
    REDIS_IMAGE,
    Resources,
    docker,
    redis_start,
    require,
)
from hybrid_gateway import storage_lock, storage_ops
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history_redis import RedisBackend
from hybrid_gateway.master_key import VaultUnavailable
from hybrid_gateway.vault import Vault
from hybrid_gateway.vault_secret import get_secret

SECRET = "sk-" + "0" * 24
NAMES = ("master-key", "history-master-key")


def scoped_backend(service):
    backend = keyring.get_keyring()
    require(type(backend).__module__ == "keyring.backends.Windows")
    backend.persist = 2
    get, put = backend.get_password, backend.set_password
    backend.get_password = lambda ignored, name: get(service, name)
    backend.set_password = lambda ignored, name, value: put(service, name, value)
    keyring.get_keyring = lambda: backend
    return backend


def child(args):
    backend = scoped_backend(args.service)
    storage_lock.profile_root = lambda: args.root / "profile"
    settings = Settings(
        _env_file=None,
        data_dir=args.root / "data",
        gateway_port=args.port,
        history_redis_port=args.redis_port,
    )
    if args.child == "init":
        # 正式 gateway 可保持運作；本探針專用 OS namespace、profile 及 Redis 完全隔離。
        # 真正舊服務停寫判據另由永久負例驗證，不修改產品判據。
        storage_ops.legacy_gateway_stopped = lambda port: None
        asyncio.run(
            storage_ops.initialize(settings, RedisBackend(args.redis_port), backend)
        )
        return
    if args.child == "check":
        vault = Vault(
            settings.vault_path,
            backend.get_password("hybrid_agent", NAMES[0]).encode("ascii"),
        )
        require(get_secret("openai", vault=vault).get_secret_value() == SECRET)
        print("SYNTHETIC_RECOVERY_OK")
        return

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
        value = "合成持久回答"
        if "format" in body:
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

    application = create_app(
        web_dist=None, settings=settings, ollama_transport=httpx.MockTransport(local)
    )

    async def forbidden_cloud(*args, **kwargs):
        raise AssertionError("CLOUD_CALL_FORBIDDEN")

    from hybrid_gateway import egress

    egress.call_provider = forbidden_cloud
    server = uvicorn.Server(
        uvicorn.Config(
            application,
            host="127.0.0.1",
            port=args.port,
            log_level="critical",
            access_log=False,
        )
    )

    @application.post("/probe/stop")
    def stop():
        server.should_exit = True
        return {"stopping": True}

    server.run()


def available_port():
    with socket.socket() as stream:
        stream.bind(("127.0.0.1", 0))
        return stream.getsockname()[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument("--child", choices=["init", "serve", "check"])
    parser.add_argument("--service")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--port", type=int)
    parser.add_argument("--redis-port", type=int)
    args = parser.parse_args()
    if args.child:
        child(args)
        return 0
    require(args.output is not None)
    resources = Resources()
    service = "hybrid_agent.probe.secure-storage." + uuid4().hex
    backend = keyring.get_keyring()
    backend.persist = 2
    report = {"synthetic_only": True, "checks": {}, "passed": False, "cloud_calls": 0}
    processes = []
    root = None
    started = time.perf_counter()
    try:
        volume = resources.volume("storage-data")
        command = ["256mb" if item == "64mb" else item for item in REDIS_COMMAND]
        name = resources.container(
            "storage", REDIS_IMAGE, command, volume=volume, loopback=True, hardened=True
        )
        redis_start(name)
        redis_port = int(
            docker("port", name, "6379/tcp").stdout.strip().rsplit(":", 1)[1]
        )
        root = Path(tempfile.mkdtemp(prefix="secure-storage-product-"))
        if root:
            cwd = root / "other-worktree"
            cwd.mkdir()
            port = available_port()
            base = [
                sys.executable,
                "-B",
                str(Path(__file__).resolve()),
                "--service",
                service,
                "--root",
                str(root),
                "--port",
                str(port),
                "--redis-port",
                str(redis_port),
            ]
            env = {k: v for k, v in os.environ.items() if not k.startswith("HYBRID_")}
            subprocess.run(
                [*base, "--child", "init"],
                cwd=cwd,
                env=env,
                capture_output=True,
                timeout=60,
                check=True,
            )
            original = [backend.get_password(service, n) for n in NAMES]
            require(all(original) and original[0] != original[1])
            report["checks"]["two_domains_initialized_readback"] = True
            url = "http://127.0.0.1:" + str(port)

            def serve(workdir):
                process = subprocess.Popen(
                    [*base, "--child", "serve"],
                    cwd=workdir,
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                processes.append(process)
                for _ in range(100):
                    if process.poll() is not None:
                        raise RuntimeError("GATEWAY_EXITED")
                    try:
                        if httpx.get(url + "/v1/keys", timeout=1).status_code == 200:
                            return process
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.1)
                raise RuntimeError("GATEWAY_NOT_READY")

            first = serve(root)
            with httpx.Client(base_url=url, timeout=15) as client:
                require(
                    client.put("/v1/keys/openai", json={"api_key": SECRET}).status_code
                    == 200
                )
                create = client.post(
                    "/v1/conversations",
                    json={"target": {"provider": "ollama", "model": "synthetic"}},
                )
                require(create.status_code == 201)
                row = create.json()
                path = "/v1/conversations/" + row["id"]
                for _ in range(100):
                    if client.get("/readyz").status_code == 200:
                        break
                    time.sleep(0.1)
                sent = client.post(
                    path + "/chat",
                    json={
                        "request_id": str(uuid4()),
                        "expected_revision": 0,
                        "message": "合成停止續聊測試",
                        "target": row["target"],
                    },
                )
                require(sent.status_code == 200)
                require(sent.json()["turn"]["result"]["route"] == "LOCAL")
            httpx.post(url + "/probe/stop", timeout=10)
            first.wait(timeout=15)
            # Windows terminate 是強制停止；POSIX 為正常 SIGTERM。
            second = serve(cwd)
            with httpx.Client(base_url=url, timeout=15) as client:
                require(client.get("/v1/keys").json()["keys"][0]["configured"])
                require(len(client.get(path).json()["turns"]) == 1)
            report["checks"]["stop_then_other_cwd_recovers_api_and_history"] = True
            second.kill()
            second.wait(timeout=15)
            docker("kill", name)
            redis_start(name)
            resumed_port = int(
                docker("port", name, "6379/tcp").stdout.strip().rsplit(":", 1)[1]
            )
            base[base.index("--redis-port") + 1] = str(resumed_port)
            report["redis_host_port_reallocated"] = resumed_port != redis_port
            third = serve(root)
            with httpx.Client(base_url=url, timeout=15) as client:
                require(client.get("/v1/keys").json()["keys"][0]["configured"])
                require(len(client.get(path).json()["turns"]) == 1)
            report["checks"]["kill_gateway_and_redis_recovers"] = True
            httpx.post(url + "/probe/stop", timeout=10)
            third.wait(timeout=15)
            subprocess.run(
                [*base, "--child", "check"],
                cwd=cwd,
                env=env,
                capture_output=True,
                timeout=30,
                check=True,
            )
            report["checks"]["api_value_decrypts_same_after_kill"] = True
            require(original == [backend.get_password(service, n) for n in NAMES])
            report["checks"]["master_keys_unchanged"] = True
            require(SECRET.encode() not in (root / "data/vault.db").read_bytes())
            report["checks"]["no_plaintext_api_on_disk"] = True
            master = original[0].encode("ascii")
            source = root / "data/vault.db"
            source_bytes = source.read_bytes()
            destination = root / "migrated/vault.db"
            migration_start = time.perf_counter()
            with storage_lock.LifecycleLock(root / "profile"):
                storage_ops.migrate_vault(source, destination, master)
                require(
                    get_secret(
                        "openai", vault=Vault(destination, master)
                    ).get_secret_value()
                    == SECRET
                )
                require(source.read_bytes() == source_bytes)
                try:
                    storage_ops.migrate_vault(source, destination, master)
                except VaultUnavailable:
                    report["checks"]["migration_existing_target_refused"] = True
                else:
                    raise RuntimeError("TARGET_OVERWRITTEN")
                link = storage_ops.os.link

                def failed_link(*args, **kwargs):
                    raise OSError("SYNTHETIC_PUBLISH_FAILURE")

                storage_ops.os.link = failed_link
                failed = root / "interrupted/vault.db"
                try:
                    storage_ops.migrate_vault(source, failed, master)
                except VaultUnavailable:
                    require(
                        storage_ops.migration_marker(failed).exists()
                        and not failed.exists()
                    )
                    require(source.read_bytes() == source_bytes)
                    require(
                        get_secret(
                            "openai", vault=Vault(source, master)
                        ).get_secret_value()
                        == SECRET
                    )
                    report["checks"][
                        "migration_interrupt_rollback_original_preserved"
                    ] = True
                finally:
                    storage_ops.os.link = link
            report["checks"]["readonly_source_migration_recovers_same_key"] = True
            report["migration_ms"] = round(
                (time.perf_counter() - migration_start) * 1000
            )
            report["vault_bytes"] = (root / "data/vault.db").stat().st_size
        report["passed"] = all(report["checks"].values())
    except Exception as error:  # noqa: BLE001
        report["failure_type"] = type(error).__name__
        report["failure_line"] = traceback.extract_tb(error.__traceback__)[-1].lineno
    finally:
        for process in processes:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=15)
        cleanup = True
        try:
            resources.cleanup()
        except Exception:  # noqa: BLE001
            cleanup = False
        for name in NAMES:
            try:
                if backend.get_password(service, name) is not None:
                    backend.delete_password(service, name)
            except Exception:  # noqa: BLE001
                cleanup = False
        if root is not None:
            try:
                shutil.rmtree(root)
            except Exception:  # noqa: BLE001
                cleanup = False
        report["cleanup"] = "passed" if cleanup else "failed"
        report["passed"] = report["passed"] and cleanup
    report["elapsed_ms"] = round((time.perf_counter() - started) * 1000)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
