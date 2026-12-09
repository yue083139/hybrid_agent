"""一次性具名容器：CAS 同形 EVAL 內 SET 遇 maxmemory 時的例外型別與寫入結果。

只用合成資料，不碰產品 volume；結束即移除容器。
"""

import json
import subprocess
import sys
import time
from datetime import UTC, datetime

import redis
from redis.exceptions import OutOfMemoryError

IMAGE = "redis@sha256:858f009f9709ce576febc734aa78b8f6d624b82571f9ddb6bda4377c833b3499"
NAME = "hybrid-probe-eval-oom"
SCRIPT = (
    "local old=redis.call('GET',KEYS[1]) if old~=ARGV[1] then return 0 end "
    "redis.call('SET',KEYS[1],ARGV[2]) return 1"
)


def docker(*args):
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=True).stdout.strip()


def main():
    subprocess.run(["docker", "rm", "-f", NAME], capture_output=True)
    command = ["redis-server", "--maxmemory-policy", "noeviction"]
    docker("run", "-d", "--name", NAME, "-p", "127.0.0.1::6379", IMAGE, *command)
    try:
        port = int(docker("port", NAME, "6379/tcp").rsplit(":", 1)[1])
        client = redis.Redis(host="127.0.0.1", port=port, socket_timeout=5)
        for _ in range(50):
            try:
                client.ping()
                break
            except redis.ConnectionError:
                time.sleep(0.2)
        client.set("probe:key", "old")
        client.config_set("maxmemory", "1")
        try:
            result = {"returned": client.eval(SCRIPT, 1, "probe:key", "old", "new" * 1000)}
        except OutOfMemoryError as error:
            result = {"exception": "OutOfMemoryError", "message": str(error)}
        except redis.ResponseError as error:
            result = {"exception": type(error).__name__, "message": str(error)}
        client.config_set("maxmemory", "0")
        result["value_after"] = client.get("probe:key").decode()
        result["redis_version"] = client.info("server")["redis_version"]
        result["redis_py"] = redis.__version__
        result["at"] = datetime.now(UTC).isoformat(timespec="seconds")
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result.get("exception") == "OutOfMemoryError" and result["value_after"] == "old" else 1
    finally:
        subprocess.run(["docker", "rm", "-f", NAME], capture_output=True)


if __name__ == "__main__":
    sys.exit(main())
