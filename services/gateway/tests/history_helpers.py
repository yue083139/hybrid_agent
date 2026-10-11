"""合成儲存只用於測試，產品不能回退到記憶體。"""

from hybrid_gateway.history_errors import HistoryError


class MemoryBackend:
    def __init__(self):
        self.values = {}
        self.writes = 0
        self.fail_at = None
        self.unknown_at = None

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
        else:
            self.values[key] = value
        if self.writes == self.unknown_at:
            raise HistoryError("HISTORY_UNAVAILABLE")
        return True

    async def close(self):
        pass
