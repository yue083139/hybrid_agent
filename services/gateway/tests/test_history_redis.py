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
