"""預設名稱補空缺與並行建立的合成驗收。"""

import asyncio

import pytest
from cryptography.fernet import Fernet
from history_helpers import MemoryBackend

from hybrid_gateway.history import ConversationStore
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.models import Target

TARGET = Target(provider="ollama", model="synthetic")


@pytest.mark.parametrize("deleted", [0, 4, 10])
def test_deleted_number_is_reused(deleted):
    async def scenario():
        store = ConversationStore(MemoryBackend(), Fernet.generate_key())
        rows = [await store.create(TARGET) for _ in range(11)]
        await store.delete(rows[deleted].id, 0)
        new = await store.create(TARGET)
        assert new.title == f"新對話 {deleted + 1}"
        assert new.id != rows[deleted].id
        with pytest.raises(HistoryError, match="CONVERSATION_NOT_FOUND"):
            await store.get(rows[deleted].id)
        assert len(await store.list()) == 11

    asyncio.run(scenario())


def test_delete_all_then_restore_starts_at_one():
    async def scenario():
        backend = MemoryBackend()
        key = Fernet.generate_key()
        store = ConversationStore(backend, key)
        for _ in range(3):
            row = await store.create(TARGET)
            await store.delete(row.id, 0)
        restored = ConversationStore(backend, key)
        assert (await restored.create(TARGET)).title == "新對話 1"

    asyncio.run(scenario())


def test_renamed_title_releases_number_and_exact_title_occupies():
    async def scenario():
        backend = MemoryBackend()
        key = Fernet.generate_key()
        store = ConversationStore(backend, key)
        first = await store.create(TARGET)
        second = await store.create(TARGET)
        await store.update(first.id, 0, title="我的合成會話")
        restored = ConversationStore(backend, key)
        assert (await restored.create(TARGET)).title == "新對話 1"
        await restored.update(second.id, 0, title="新對話 3")
        assert (await restored.create(TARGET)).title == "新對話 2"
        assert (await restored.create(TARGET)).title == "新對話 4"
        assert (await restored.get(first.id)).title == "我的合成會話"

    asyncio.run(scenario())


@pytest.mark.parametrize("title", ["新對話 01", "新對話1", "合成 1"])
def test_only_exact_candidate_names_occupy(title):
    async def scenario():
        store = ConversationStore(MemoryBackend(), Fernet.generate_key())
        row = await store.create(TARGET)
        await store.update(row.id, 0, title=title)
        assert (await store.create(TARGET)).title == "新對話 1"

    asyncio.run(scenario())


def test_concurrent_stores_allocate_distinct_smallest_numbers():
    class Interleaved(MemoryBackend):
        async def keys(self):
            keys = await super().keys()
            await asyncio.sleep(0)
            return keys

        async def read(self, key):
            value = await super().read(key)
            await asyncio.sleep(0)
            return value

    async def scenario():
        backend = Interleaved()
        key = Fernet.generate_key()
        stores = [ConversationStore(backend, key) for _ in range(4)]
        original = await stores[0].create(TARGET)
        await stores[0].delete(original.id, 0)
        rows = await asyncio.gather(*(store.create(TARGET) for store in stores))
        assert sorted(row.title for row in rows) == [f"新對話 {i}" for i in range(1, 5)]
        assert len(await stores[0].list()) == 4

    asyncio.run(scenario())


def test_rename_during_create_invalidates_title_snapshot():
    class RenameDuringCreate(MemoryBackend):
        rename = None

        async def write(self, key, value, expected, *, snapshot=None):
            if snapshot is not None and self.rename:
                rename, self.rename = self.rename, None
                await rename()
            return await super().write(key, value, expected, snapshot=snapshot)

    async def scenario():
        backend = RenameDuringCreate()
        store = ConversationStore(backend, Fernet.generate_key())
        row = await store.create(TARGET)
        backend.rename = lambda: store.update(row.id, 0, title="新對話 2")
        assert (await store.create(TARGET)).title == "新對話 1"
        assert (await store.get(row.id)).title == "新對話 2"

    asyncio.run(scenario())


def test_snapshot_conflicts_are_bounded_and_do_not_write():
    class AlwaysConflicting(MemoryBackend):
        attempts = 0

        async def write(self, key, value, expected, *, snapshot=None):
            if snapshot is not None:
                self.attempts += 1
                return False
            return await super().write(key, value, expected)

    async def scenario():
        backend = AlwaysConflicting()
        store = ConversationStore(backend, Fernet.generate_key())
        with pytest.raises(HistoryError, match="REVISION_CONFLICT"):
            await store.create(TARGET)
        assert backend.attempts == 8
        assert backend.values == {}

    asyncio.run(scenario())
