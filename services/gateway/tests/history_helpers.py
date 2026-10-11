"""合成儲存只用於測試，產品不能回退到記憶體。"""

from hybrid_gateway.history_errors import HistoryError


class MemoryBackend:
    def __init__(self):
        self.values = {}
        self.sequence = 0
        self.writes = 0
        self.fail_at = None
        self.unknown_at = None

    async def keys(self):
        return list(self.values)

    async def read(self, key):
        return self.values.get(key)

    async def ordinal(self):
        self.sequence += 1
        return self.sequence

    async def write(self, key, value, expected):
        self.writes += 1
        if self.writes == self.fail_at:
            raise HistoryError("HISTORY_UNAVAILABLE")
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
