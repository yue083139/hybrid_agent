"""以專用迴環容器驗證固定 redis-py 版本、同連線耐久確認與單鍵 CAS。"""

import argparse
import asyncio
import json
from pathlib import Path

import redis
import redis.asyncio as aio
from conversation_store_probe import (
    REDIS_COMMAND,
    REDIS_IMAGE,
    Resources,
    docker,
    redis_start,
    require,
)
from redis.backoff import NoBackoff
from redis.retry import Retry

CAS = """
local current = redis.call('GET', KEYS[1])
if not current then return -1 end
if current ~= ARGV[1] then return 0 end
redis.call('SET', KEYS[1], ARGV[2])
return 1
"""


async def check(port):
    client = aio.Redis(
        host="127.0.0.1",
        port=port,
        socket_connect_timeout=1,
        socket_timeout=3,
        retry=Retry(NoBackoff(), 0),
    )
    try:
        async with client.client() as connection:
            first = await connection.client_id()
            require(await connection.set("synthetic", "synthetic-old", nx=True))
            require(await connection.execute_command("WAITAOF", 1, 0, 2000) == [1, 0])
            require(
                await connection.eval(
                    CAS, 1, "synthetic", "synthetic-old", "synthetic-new"
                )
                == 1
            )
            require(await connection.execute_command("WAITAOF", 1, 0, 2000) == [1, 0])
            require(
                await connection.eval(CAS, 1, "synthetic", "synthetic-old", "invalid")
                == 0
            )
            require(await connection.get("synthetic") == b"synthetic-new")
            await connection.delete("synthetic")
            require(
                await connection.eval(CAS, 1, "synthetic", "synthetic-new", "invalid")
                == -1
            )
            require(await connection.get("synthetic") is None)
            require(await connection.client_id() == first)
        require(client.connection_pool.connection_kwargs["retry"].get_retries() == 0)
        return {
            "same_connection_waitaof": True,
            "cas_conflict_rejected": True,
            "delete_not_resurrected": True,
            "retries": 0,
        }
    finally:
        await client.aclose()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    resources = Resources()
    result = {"synthetic_only": True, "redis_py": redis.__version__, "passed": False}
    try:
        volume = resources.volume("client-data")
        name = resources.container(
            "client", REDIS_IMAGE, REDIS_COMMAND, volume=volume, loopback=True
        )
        redis_start(name)
        port = docker("port", name, "6379/tcp").stdout.strip()
        require(port.startswith("127.0.0.1:"))
        result["checks"] = asyncio.run(check(int(port.rsplit(":", 1)[1])))
        result["loopback_only"] = True
        result["passed"] = True
    except (RuntimeError, OSError, ValueError, redis.RedisError) as error:
        result["failure_type"] = type(error).__name__
    finally:
        try:
            resources.cleanup()
            result["cleanup"] = "passed"
        except (RuntimeError, OSError, ValueError) as error:
            result["cleanup"] = type(error).__name__
            result["passed"] = False
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
