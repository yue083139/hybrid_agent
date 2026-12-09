"""合成儲存只用於測試，產品不能回退到記憶體。"""

import asyncio

from hybrid_gateway.history_errors import HistoryError


class MemoryBackend:
    def __init__(self):
        self.values = {}
        self.writes = 0
        self.fail_at = None
        self.unknown_at = None
        # history-data-controls：設定鍵與會話鍵分開放，keys() 只列會話鍵（同 Redis 前綴掃描）。
        self.setting = None
        self.compactions = 0
        self.compact_result = True
        self.dirty = False
        self.compaction_lock = asyncio.Lock()
        self.fail_purge = False
        self.fail_sweep_delete = False
        self.before_sweep_delete = None

    async def keys(self):
        return list(self.values)

    async def read(self, key):
        return self.values.get(key)

    async def write(self, key, value, expected, *, snapshot=None):
        self.writes += 1
        if self.writes == self.fail_at:
            raise HistoryError("HISTORY_UNAVAILABLE")
        if snapshot is not None and self.values != snapshot:
            return False
        if self.values.get(key) != expected:
            return False
        if expected is None and value is not None and len(self.values) >= 128:
            raise HistoryError("HISTORY_LIMIT")
        if value is None:
            self.values.pop(key, None)
            self.dirty = True
        else:
            self.values[key] = value
        if self.writes == self.unknown_at:
            raise HistoryError("HISTORY_UNAVAILABLE")
        return True

    async def read_setting(self):
        return self.setting

    async def write_setting(self, value, expected):
        if self.setting != expected:
            return False
        self.setting = value
        return True

    async def purge(self):
        if self.fail_purge:
            raise HistoryError("HISTORY_UNAVAILABLE")
        count = len(self.values)
        self.values.clear()
        self.dirty = True
        return count

    async def sweep_delete(self, key, expected, setting):
        if self.before_sweep_delete is not None:
            hook, self.before_sweep_delete = self.before_sweep_delete, None
            await hook()
        if self.fail_sweep_delete:
            raise HistoryError("HISTORY_UNAVAILABLE")
        if self.values.get(key) != expected or self.setting != setting:
            return False
        self.values.pop(key)
        self.dirty = True
        return True

    async def compact(self):
        self.compactions += 1
        if self.compact_result:
            self.dirty = False
        return self.compact_result

    async def close(self):
        pass
