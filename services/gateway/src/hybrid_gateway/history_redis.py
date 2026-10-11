"""只連本機 Redis；寫入與 WAITAOF 共用一條不重試的連線。"""

import redis.asyncio as redis
from redis.backoff import NoBackoff
from redis.exceptions import OutOfMemoryError
from redis.retry import Retry

from hybrid_gateway.history_errors import HistoryError

PREFIX = "history:v1:conversation:"
CAS = """
local old=redis.call('GET',KEYS[1])
if ARGV[1]=='create' then
  if old then return 0 end
  local current=redis.call('KEYS','history:v1:conversation:*')
  if #current>=128 then return -2 end
  if ARGV[4]=='snapshot' then
    if #current~=#KEYS-1 then return 0 end
    for i=2,#KEYS do
      if redis.call('GET',KEYS[i])~=ARGV[i+3] then return 0 end
    end
  end
else
  if not old or old~=ARGV[2] then return 0 end
end
if ARGV[1]=='delete' then redis.call('DEL',KEYS[1])
else redis.call('SET',KEYS[1],ARGV[3]) end
return 1
"""


class RedisBackend:
    def __init__(self, port=16379):
        self.client = redis.Redis(
            host="127.0.0.1",
            port=port,
            socket_connect_timeout=1,
            socket_timeout=3,
            retry=Retry(NoBackoff(), 0),
        )

    async def check(self, connection):
        config = await connection.config_get(
            "appendonly", "appendfsync", "maxmemory-policy", "maxmemory", "aof-load-truncated"
        )
        wanted = {
            "appendonly": "yes",
            "appendfsync": "always",
            "maxmemory-policy": "noeviction",
            "maxmemory": "268435456",
            "aof-load-truncated": "no",
        }
        info = await connection.info("server")
        if config != wanted or info.get("redis_version") != "7.4.11":
            raise HistoryError("HISTORY_UNAVAILABLE")
        state = await connection.info("persistence")
        if state.get("aof_enabled") != 1 or state.get("aof_last_write_status") != "ok":
            raise HistoryError("HISTORY_UNAVAILABLE")

    async def acknowledged(self, connection):
        if await connection.execute_command("WAITAOF", 1, 0, 2000) != [1, 0]:
            raise HistoryError("HISTORY_UNAVAILABLE")

    async def keys(self):
        try:
            async with self.client.client() as connection:
                await self.check(connection)
                keys = set()
                async for key in connection.scan_iter(match=PREFIX + "*", count=128):
                    keys.add(key.decode("ascii"))
                    if len(keys) > 128:
                        raise HistoryError("HISTORY_CORRUPT")
                return list(keys)
        except HistoryError:
            raise
        except Exception:
            raise HistoryError() from None

    async def read(self, key):
        try:
            async with self.client.client() as connection:
                await self.check(connection)
                return await connection.get(key)
        except HistoryError:
            raise
        except Exception:
            raise HistoryError() from None

    async def write(self, key, value, expected, *, snapshot=None):
        try:
            async with self.client.client() as connection:
                await self.check(connection)
                mode = "create" if expected is None else "delete" if value is None else "update"
                keys = [key]
                args = [mode, expected or b"", value or b"", "snapshot" if snapshot is not None else ""]
                if snapshot is not None:
                    keys.extend(snapshot)
                    args.extend(snapshot.values())
                result = await connection.eval(CAS, len(keys), *keys, *args)
                if result == -2:
                    raise HistoryError("HISTORY_LIMIT")
                if result == 0:
                    return False
                await self.acknowledged(connection)
                return True
        except OutOfMemoryError:
            raise HistoryError("HISTORY_LIMIT") from None
        except HistoryError:
            raise
        except Exception:
            raise HistoryError() from None

    async def close(self):
        await self.client.aclose()
