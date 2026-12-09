"""會話加密、CAS、冪等及刪除競態的永久驗收。"""

import asyncio
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from history_helpers import MemoryBackend

from hybrid_gateway.conversation_models import ContextUsage, ConversationChat
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.models import ChatResponse, Target

TARGET = Target(provider="ollama", model="synthetic")


def body(revision=0, message="合成問題", request_id=None):
    return ConversationChat(
        request_id=request_id or str(uuid4()), expected_revision=revision, message=message, target=TARGET
    )


def answer():
    return ChatResponse(
        answer="合成答案",
        level="SAFE",
        categories=[],
        spans=[],
        reason_code="CLEAN",
        route="LOCAL",
        requested_provider="ollama",
        sources=[],
    )


def usage():
    return ContextUsage(included_turns=0, omitted_turns=0, input_characters=50)


def run(coro):
    return asyncio.run(coro)


def test_refresh_encryption_and_isolation():
    async def scenario():
        backend = MemoryBackend()
        key = Fernet.generate_key()
        store = ConversationStore(backend, key)
        a = await store.create(TARGET)
        b = await store.create(TARGET)
        w = await store.reserve(a.id, body())
        await store.start(a.id, w.token)
        await store.complete(a.id, w.token, answer(), usage())
        restored = ConversationStore(backend, key)
        assert len((await restored.get(a.id)).turns) == 1
        assert (await restored.get(b.id)).turns == []
        assert all("合成問題".encode() not in value for value in backend.values.values())
        assert len(await restored.list()) == 2

    run(scenario())


@pytest.mark.parametrize("damage", ["wrong_key", "tamper", "swap", "version"])
def test_corrupt_is_not_reset(damage):
    async def scenario():
        backend = MemoryBackend()
        key = Fernet.generate_key()
        store = ConversationStore(backend, key)
        a = await store.create(TARGET)
        b = await store.create(TARGET)
        if damage == "wrong_key":
            store = ConversationStore(backend, Fernet.generate_key())
        elif damage == "tamper":
            backend.values[store.key(a.id)] = b"corrupt"
        elif damage == "swap":
            backend.values[store.key(a.id)] = backend.values[store.key(b.id)]
        else:
            import json

            cipher = store.cipher
            value = json.loads(cipher.decrypt(backend.values[store.key(a.id)]))
            value["version"] = 99
            backend.values[store.key(a.id)] = cipher.encrypt(json.dumps(value).encode())
        before = dict(backend.values)
        with pytest.raises(HistoryError, match="HISTORY_CORRUPT"):
            await store.get(a.id)
        assert backend.values == before

    run(scenario())


def test_idempotency_conflict_and_busy():
    async def scenario():
        store = ConversationStore(MemoryBackend(), Fernet.generate_key())
        a = await store.create(TARGET)
        request = body()
        work = await store.reserve(a.id, request)
        with pytest.raises(HistoryError, match="CONVERSATION_BUSY"):
            await store.reserve(a.id, body())
        await store.start(a.id, work.token)
        await store.complete(a.id, work.token, answer(), usage())
        replay = await store.reserve(a.id, request)
        assert replay.token is None and replay.turn.result.answer == "合成答案"
        with pytest.raises(HistoryError, match="REQUEST_CONFLICT"):
            await store.reserve(a.id, body(message="不同", request_id=request.request_id))
        assert len((await store.get(a.id)).turns) == 1

    run(scenario())


def test_revision_and_deleted_work_never_resurrect():
    async def scenario():
        store = ConversationStore(MemoryBackend(), Fernet.generate_key())
        a = await store.create(TARGET)
        a = await store.update(a.id, 0, title="合成標題")
        with pytest.raises(HistoryError, match="REVISION_CONFLICT"):
            await store.update(a.id, 0, title="覆寫")
        work = await store.reserve(a.id, body(a.revision))
        await store.start(a.id, work.token)
        current = await store.get(a.id)
        await store.delete(a.id, current.revision)
        with pytest.raises(HistoryError, match="CONVERSATION_NOT_FOUND"):
            await store.complete(a.id, work.token, answer(), usage())
        assert await store.list() == []

    run(scenario())


def test_started_unknown_is_not_replayed_and_reserved_can_takeover():
    async def scenario():
        now = [100.0]
        store = ConversationStore(MemoryBackend(), Fernet.generate_key(), clock=lambda: now[0])
        a = await store.create(TARGET)
        request = body()
        first = await store.reserve(a.id, request)
        now[0] += 301
        takeover = await store.reserve(a.id, request)
        assert takeover.token != first.token
        with pytest.raises(HistoryError):
            await store.start(a.id, first.token)
        await store.start(a.id, takeover.token)
        now[0] += 301
        with pytest.raises(HistoryError, match="REQUEST_OUTCOME_UNKNOWN"):
            await store.reserve(a.id, request)
        assert (await store.get(a.id)).turns[0].status == "unknown"

    run(scenario())


@pytest.mark.parametrize("phase", [1, 2, 3])
def test_durability_failure_not_success(phase):
    async def scenario():
        backend = MemoryBackend()
        store = ConversationStore(backend, Fernet.generate_key())
        a = await store.create(TARGET)
        backend.unknown_at = backend.writes + phase
        with pytest.raises(HistoryError, match="HISTORY_UNAVAILABLE"):
            work = await store.reserve(a.id, body())
            await store.start(a.id, work.token)
            await store.complete(a.id, work.token, answer(), usage())

    run(scenario())


def test_quota_and_pending_metadata():
    async def scenario():
        store = ConversationStore(MemoryBackend(), Fernet.generate_key())
        for _ in range(128):
            await store.create(TARGET)
        with pytest.raises(HistoryError, match="HISTORY_LIMIT"):
            await store.create(TARGET)
        a = (await store.list())[0]
        work = await store.reserve(a.id, body(a.revision))
        with pytest.raises(HistoryError, match="CONVERSATION_BUSY"):
            await store.update(a.id, work.conversation.revision, title="忙碌")

    run(scenario())


def test_concurrent_updates_only_one_revision_wins():
    class Interleaved(MemoryBackend):
        async def read(self, key):
            value = await super().read(key)
            await asyncio.sleep(0)
            return value

    async def scenario():
        store = ConversationStore(Interleaved(), Fernet.generate_key())
        row = await store.create(TARGET)
        results = await asyncio.gather(
            store.update(row.id, 0, title="合成甲"),
            store.update(row.id, 0, title="合成乙"),
            return_exceptions=True,
        )
        assert sum(isinstance(result, HistoryError) for result in results) == 1
        assert (await store.get(row.id)).revision == 1

    run(scenario())


def test_turn_and_byte_limits_reject_without_mutating_ciphertext():
    async def scenario():
        store = ConversationStore(MemoryBackend(), Fernet.generate_key())
        row = await store.create(TARGET)
        envelope, previous = await store.load(row.id)
        from hybrid_gateway.conversation_models import ConversationTurn

        for _ in range(100):
            envelope.conversation.turns.append(
                ConversationTurn(
                    request_id=str(uuid4()),
                    message="合成",
                    target=TARGET,
                    status="completed",
                    result=answer(),
                    context=usage(),
                    error_code=None,
                    created_at=store.now(),
                )
            )
        await store.save(envelope, previous)
        with pytest.raises(HistoryError, match="HISTORY_LIMIT"):
            await store.reserve(row.id, body(envelope.conversation.revision))
        fresh = await store.create(TARGET)
        work = await store.reserve(fresh.id, body())
        await store.start(fresh.id, work.token)
        large = answer()
        large.answer = "a" * (2 * 1024 * 1024)
        with pytest.raises(HistoryError, match="HISTORY_LIMIT"):
            await store.complete(fresh.id, work.token, large, usage())
        # 超量結果不得寫入；確定未寫入時該輪即收尾為失敗（conversation-limit-release D1）。
        stored = await store.get(fresh.id)
        assert stored.pending_request_id is None
        turn = stored.turns[-1]
        assert (turn.status, turn.error_code, turn.result) == ("failed", "HISTORY_LIMIT", None)
        assert all(len(value) < 1024 * 1024 for value in store.backend.values.values())

    run(scenario())


@pytest.mark.parametrize("damage", ["wrong_key", "tamper"])
def test_create_refuses_unreadable_existing_store(damage):
    async def scenario():
        backend = MemoryBackend()
        store = ConversationStore(backend, Fernet.generate_key())
        existing = await store.create(TARGET)
        if damage == "wrong_key":
            store = ConversationStore(backend, Fernet.generate_key())
        else:
            backend.values[store.key(existing.id)] = b"corrupt"
        before = dict(backend.values)
        with pytest.raises(HistoryError, match="HISTORY_CORRUPT"):
            await store.create(TARGET)
        assert backend.values == before

    run(scenario())


def test_completed_replay_requires_fresh_durability_ack():
    async def scenario():
        backend = MemoryBackend()
        store = ConversationStore(backend, Fernet.generate_key())
        existing = await store.create(TARGET)
        request = body()
        work = await store.reserve(existing.id, request)
        await store.start(existing.id, work.token)
        backend.unknown_at = backend.writes + 1
        with pytest.raises(HistoryError, match="HISTORY_UNAVAILABLE"):
            await store.complete(existing.id, work.token, answer(), usage())
        revision = (await store.get(existing.id)).revision
        backend.fail_at = backend.writes + 1
        with pytest.raises(HistoryError, match="HISTORY_UNAVAILABLE"):
            await store.reserve(existing.id, request)
        backend.fail_at = None
        replay = await store.reserve(existing.id, request)
        assert replay.token is None and replay.turn.result.answer == "合成答案"
        assert replay.conversation.revision == revision
        assert len((await store.get(existing.id)).turns) == 1

    run(scenario())
