"""固定 SDK 回傳及持久設定的永久負例。"""

import asyncio

import pytest

from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.history_redis import RedisBackend


class Connection:
    def __init__(self, change=None):
        self.change = change

    async def config_get(self, *args):
        config = {
            "appendonly": "yes",
            "appendfsync": "always",
            "maxmemory-policy": "noeviction",
            "maxmemory": "268435456",
            "aof-load-truncated": "no",
        }
        if self.change:
            config.update(self.change)
        return config

    async def info(self, section):
        return (
            {"redis_version": "7.4.11"}
            if section == "server"
            else {"aof_enabled": 1, "aof_last_write_status": "ok"}
        )


def test_fixed_sdk_config_strings_accepted():
    asyncio.run(RedisBackend().check(Connection()))


@pytest.mark.parametrize(
    "change",
    [
        {"appendfsync": "everysec"},
        {"appendonly": "no"},
        {"maxmemory-policy": "allkeys-lru"},
        {"aof-load-truncated": "yes"},
    ],
)
def test_unsafe_persistence_refused(change):
    with pytest.raises(HistoryError, match="HISTORY_UNAVAILABLE"):
        asyncio.run(RedisBackend().check(Connection(change)))


@pytest.mark.parametrize("outcome", [1, 0, "ack_failure"])
def test_snapshot_arguments_and_acknowledgement(outcome):
    class SnapshotConnection(Connection):
        acknowledged = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def eval(self, script, count, *args):
            assert count == 2
            assert args == (
                "history:v1:conversation:new",
                "history:v1:conversation:old",
                "create",
                b"",
                b"synthetic-new",
                "snapshot",
                b"synthetic-old",
            )
            return 0 if outcome == 0 else 1

        async def execute_command(self, *args):
            self.acknowledged = True
            return [0, 0] if outcome == "ack_failure" else [1, 0]

    class Client:
        def client(self):
            return connection

    connection = SnapshotConnection()
    backend = RedisBackend()
    backend.client = Client()
    operation = backend.write(
        "history:v1:conversation:new",
        b"synthetic-new",
        None,
        snapshot={"history:v1:conversation:old": b"synthetic-old"},
    )
    if outcome == "ack_failure":
        with pytest.raises(HistoryError, match="HISTORY_UNAVAILABLE"):
            asyncio.run(operation)
    else:
        assert asyncio.run(operation) == bool(outcome)
    assert connection.acknowledged == (outcome != 0)
