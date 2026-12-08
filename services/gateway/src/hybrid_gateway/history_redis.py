"""只連本機 Redis；寫入與 WAITAOF 共用一條不重試的連線。"""

import asyncio
import time

import redis.asyncio as redis
from redis.backoff import NoBackoff
from redis.exceptions import OutOfMemoryError
from redis.retry import Retry

from hybrid_gateway.history_errors import HistoryError

PREFIX = "history:v1:conversation:"
SETTINGS_KEY = "history:v1:settings"
COMPACT_TIMEOUT = 30
COMPACT_POLL = 0.2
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


# 設定鍵獨立寫入：不計入、也不受 128 會話上限（history-data-controls D1）。
PUT_SETTING = """
local old=redis.call('GET',KEYS[1])
if ARGV[1]=='' then
  if old then return 0 end
else
  if not old or old~=ARGV[1] then return 0 end
end
if ARGV[2]=='' then redis.call('DEL',KEYS[1]) else redis.call('SET',KEYS[1],ARGV[2]) end
return 1
"""

# 單一 EVAL 內刪全部會話鍵，不留半刪（D4）。
PURGE = """
local keys=redis.call('KEYS','history:v1:conversation:*')
for i=1,#keys do redis.call('DEL',keys[i]) end
return #keys
"""

# 會話密文與清掃開始時的設定密文都須未變才刪（D3）。
SWEEP_DELETE = """
local old=redis.call('GET',KEYS[1])
if not old or old~=ARGV[1] then return 0 end
local setting=redis.call('GET',KEYS[2])
if not setting or setting~=ARGV[2] then return 0 end
redis.call('DEL',KEYS[1])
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
        # 自上次成功重寫後是否有刪除；只在本行程內，啟動清掃一律重寫一次補上（D5）。
        self.dirty = False
        # 單調遞增的刪除計數：重寫完成時只有在送出 BGREWRITEAOF 之後無新刪除才可清 dirty（D5）。
        self.deletions = 0
        self.compaction_lock = asyncio.Lock()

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
                if mode == "delete":
                    self.deleted()
                return True
        except OutOfMemoryError:
            raise HistoryError("HISTORY_LIMIT") from None
        except HistoryError:
            raise
        except Exception:
            raise HistoryError() from None

    async def read_setting(self):
        return await self.read(SETTINGS_KEY)

    async def evaluate(self, script, keys, args):
        try:
            async with self.client.client() as connection:
                await self.check(connection)
                result = await connection.eval(script, len(keys), *keys, *args)
                if result:
                    await self.acknowledged(connection)
                return result
        except OutOfMemoryError:
            raise HistoryError("HISTORY_LIMIT") from None
        except HistoryError:
            raise
        except Exception:
            raise HistoryError() from None

    async def write_setting(self, value, expected):
        return bool(await self.evaluate(PUT_SETTING, [SETTINGS_KEY], [expected or b"", value or b""]))

    async def purge(self):
        try:
            async with self.client.client() as connection:
                await self.check(connection)
                count = await connection.eval(PURGE, 0)
                await self.acknowledged(connection)
        except HistoryError:
            raise
        except Exception:
            raise HistoryError() from None
        self.deleted()
        return int(count)

    async def sweep_delete(self, key, expected, setting):
        deleted = bool(await self.evaluate(SWEEP_DELETE, [key, SETTINGS_KEY], [expected, setting]))
        if deleted:
            self.deleted()
        return deleted

    def deleted(self):
        self.deletions += 1
        self.dirty = True

    async def compact(self):
        """回傳是否證明有一次在呼叫之後才開始、且成功完成的 AOF 重寫。"""
        try:
            async with self.client.client() as connection:
                await self.check(connection)
                deadline = time.monotonic() + COMPACT_TIMEOUT
                # 刪除前已開始或已排程的重寫，其 fork 快照可能仍含舊密文：先等它結束再取基準。
                state = await self.idle(connection, deadline)
                if state is None:
                    return False
                baseline = int(state["aof_rewrites"])
                seen = self.deletions
                await connection.execute_command("BGREWRITEAOF")
                while time.monotonic() < deadline:
                    state = await connection.info("persistence")
                    if (
                        int(state.get("aof_rewrite_in_progress", 1)) == 0
                        and int(state.get("aof_rewrite_scheduled", 1)) == 0
                        and int(state.get("aof_rewrites", baseline)) > baseline
                    ):
                        if state.get("aof_last_bgrewrite_status") != "ok":
                            return False
                        if self.deletions == seen:
                            self.dirty = False
                        return True
                    await asyncio.sleep(COMPACT_POLL)
                return False
        except Exception:
            return False

    @staticmethod
    async def idle(connection, deadline):
        while True:
            state = await connection.info("persistence")
            if (
                int(state.get("aof_rewrite_in_progress", 1)) == 0
                and int(state.get("aof_rewrite_scheduled", 1)) == 0
            ):
                return state if "aof_rewrites" in state else None
            if time.monotonic() >= deadline:
                return None
            await asyncio.sleep(COMPACT_POLL)

    async def close(self):
        await self.client.aclose()
