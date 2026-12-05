"""本地長回答無期限、分類有界與處理保留故障的永久驗收。"""

import asyncio
from types import SimpleNamespace

import httpx
import pytest
from cryptography.fernet import Fernet
from history_helpers import MemoryBackend
from test_conversation_api import create
from test_conversation_api import setup as setup
from test_conversations import TARGET, answer, body, usage

from hybrid_gateway import history
from hybrid_gateway.api import conversations
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.models import ClassifyResponse
from hybrid_gateway.ollama_client import LocalAnswer, OllamaClient
from hybrid_gateway.risk import Decision


def test_local_answer_read_is_unbounded_but_classifier_and_metadata_are_bounded():
    observed = []

    def handler(request):
        observed.append((request.url.path, request.extensions["timeout"]))
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={"details": {"format": "gguf"}, "model_info": {"synthetic": 1}})
        return httpx.Response(
            200, json={"done": True, "prompt_eval_count": 20, "message": {"content": "合成"}}
        )

    async def scenario():
        client = OllamaClient("http://127.0.0.1:11434", "qwen3:4b", httpx.MockTransport(handler))
        try:
            await client.answer("合成問題")
            await client.structured([], {})
        finally:
            await client.client.aclose()

    asyncio.run(scenario())
    assert observed[2][1] == {"connect": 30, "read": None, "write": 30, "pool": 30}
    assert all(value["read"] == 30 for index, (_, value) in enumerate(observed) if index != 2)


@pytest.mark.parametrize(
    "provider,level,route", [("ollama", "SAFE", "CLOUD"), ("openai", "HIGH_RISK", "LOCAL")]
)
def test_local_generation_outlives_conversation_deadline(setup, monkeypatch, provider, level, route):
    make, _, cloud_calls = setup
    real_timeout = asyncio.timeout
    deadlines = []

    def short_deadline(seconds):
        timer = real_timeout(0.01 if seconds == 240 else seconds)
        if seconds == 240:
            deadlines.append(timer)
        return timer

    async def prepared(*args, **kwargs):
        result = ClassifyResponse(level=level, categories=[], spans=[], reason_code="CLEAN", route=route)
        return SimpleNamespace(
            decision=Decision(result, "合成問題", {}),
            original="合成問題",
            usage=usage(),
            current_spans=[],
            current_highlights=[],
            overridden=False,
        )

    async def local_answer(*args):
        await asyncio.sleep(0.03)
        return LocalAnswer("合成長回答", None)

    monkeypatch.setattr(conversations.asyncio, "timeout", short_deadline)
    monkeypatch.setattr(conversations, "prepare_context", prepared)
    monkeypatch.setattr(OllamaClient, "answer", local_answer)
    with make() as client:
        row = create(client)
        payload = body().model_dump(mode="json")
        payload["target"] = {"provider": provider, "model": "synthetic"}
        response = client.post("/v1/conversations/" + row["id"] + "/chat", json=payload)
        assert response.status_code == 200
        value = response.json()
        assert value["turn"]["result"]["answer"] == "合成長回答"
        assert value["turn"]["result"]["route"] == "LOCAL"
        assert deadlines[-1].when() is None
        assert cloud_calls == []


def test_live_lease_renewal_crosses_old_expiry_without_revision_changes(monkeypatch):
    monkeypatch.setattr(history, "LEASE_RENEW_INTERVAL", 0.001, raising=False)

    async def scenario():
        now = [100.0]
        store = ConversationStore(MemoryBackend(), Fernet.generate_key(), clock=lambda: now[0])
        row = await store.create(TARGET)
        work = await store.reserve(row.id, body())
        await store.start(row.id, work.token)
        revision = (await store.get(row.id)).revision

        async def generate():
            for _ in range(7):
                now[0] += 60
                await asyncio.sleep(0.003)
                current = await store.get(row.id)
                assert current.turns[-1].status == "pending"
                assert current.revision == revision
            return answer()

        result = await store.run_with_lease(row.id, work.token, generate)
        await store.complete(row.id, work.token, result, usage())
        assert (await store.get(row.id)).turns[-1].status == "completed"
        assert (await store.get(row.id)).revision == revision + 1

    asyncio.run(scenario())


@pytest.mark.parametrize("fault", ["write", "ack", "delete", "cancel"])
def test_lease_fault_or_cancellation_stops_generation_and_never_resurrects(monkeypatch, fault):
    monkeypatch.setattr(history, "LEASE_RENEW_INTERVAL", 0.001, raising=False)

    async def scenario():
        now = [100.0]
        backend = MemoryBackend()
        store = ConversationStore(backend, Fernet.generate_key(), clock=lambda: now[0])
        row = await store.create(TARGET)
        request = body()
        work = await store.reserve(row.id, request)
        await store.start(row.id, work.token)
        started = asyncio.Event()
        cancelled = asyncio.Event()
        if fault == "write":
            backend.fail_at = backend.writes + 2
        if fault == "ack":
            backend.unknown_at = backend.writes + 2

        async def generate():
            started.set()
            try:
                if fault == "delete":
                    await store.delete(row.id, (await store.get(row.id)).revision)
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        task = asyncio.create_task(store.run_with_lease(row.id, work.token, generate))
        await asyncio.wait_for(started.wait(), 0.5)
        if fault == "cancel":
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            with pytest.raises(HistoryError):
                await task
        assert cancelled.is_set()
        if fault == "delete":
            assert await store.list() == []
        else:
            now[0] += 301
            assert (await store.get(row.id)).turns[-1].status == "unknown"
            with pytest.raises(HistoryError, match="REQUEST_OUTCOME_UNKNOWN"):
                await store.reserve(row.id, request)

    asyncio.run(scenario())


def test_cloud_generation_keeps_conversation_deadline(setup, monkeypatch):
    from hybrid_gateway import egress
    from hybrid_gateway.providers import ProviderAnswer

    make, _, _ = setup
    real_timeout = asyncio.timeout
    deadlines = []

    def short_deadline(seconds):
        timer = real_timeout(0.01 if seconds == 240 else seconds)
        if seconds == 240:
            deadlines.append(timer)
        return timer

    async def prepared(*args, **kwargs):
        result = ClassifyResponse(level="SAFE", categories=[], spans=[], reason_code="CLEAN", route="CLOUD")
        return SimpleNamespace(
            decision=Decision(result, "合成", {}),
            original="合成",
            usage=usage(),
            current_spans=[],
            current_highlights=[],
            overridden=False,
        )

    async def cloud(*args, **kwargs):
        await asyncio.sleep(0.03)
        return ProviderAnswer(text="合成雲端", sources=[])

    monkeypatch.setattr(conversations.asyncio, "timeout", short_deadline)
    monkeypatch.setattr(conversations, "prepare_context", prepared)
    monkeypatch.setattr(egress, "call_provider", cloud)
    with make() as client:
        row = create(client)
        payload = body().model_dump(mode="json")
        payload["target"] = {"provider": "openai", "model": "synthetic"}
        response = client.post("/v1/conversations/" + row["id"] + "/chat", json=payload)
        assert response.json() == {"code": "REQUEST_OUTCOME_UNKNOWN"}
        assert deadlines[-1].when() is not None


def test_initial_renewal_failure_prevents_generation():
    async def scenario():
        backend = MemoryBackend()
        store = ConversationStore(backend, Fernet.generate_key())
        row = await store.create(TARGET)
        work = await store.reserve(row.id, body())
        await store.start(row.id, work.token)
        backend.fail_at = backend.writes + 1

        async def generate():
            pytest.fail("續期失敗後不得生成")

        with pytest.raises(HistoryError, match="HISTORY_UNAVAILABLE"):
            await store.run_with_lease(row.id, work.token, generate)

    asyncio.run(scenario())


def test_simultaneous_generation_completion_and_renewal_failure_prefers_failure(monkeypatch):
    monkeypatch.setattr(history, "LEASE_RENEW_INTERVAL", 0)

    async def scenario():
        ready = asyncio.Event()
        completed = asyncio.Event()

        class Store(ConversationStore):
            renewals = 0

            async def renew(self, cid, token):
                self.renewals += 1
                if self.renewals > 1:
                    ready.set()
                    raise HistoryError("HISTORY_UNAVAILABLE")

        store = Store(MemoryBackend(), Fernet.generate_key())

        async def generate():
            await ready.wait()
            completed.set()
            return "合成成功結果"

        with pytest.raises(HistoryError, match="HISTORY_UNAVAILABLE"):
            await store.run_with_lease("synthetic", "synthetic", generate)
        assert completed.is_set()
        assert len(asyncio.all_tasks()) == 1

    asyncio.run(scenario())


def test_cancellation_during_renewal_acknowledgement_drains_both_tasks(monkeypatch):
    monkeypatch.setattr(history, "LEASE_RENEW_INTERVAL", 0.001)

    async def scenario():
        entered = asyncio.Event()
        drained = asyncio.Event()
        generated = asyncio.Event()

        class Backend(MemoryBackend):
            block = False

            async def write(self, key, value, expected, *, snapshot=None):
                result = await super().write(key, value, expected, snapshot=snapshot)
                if self.block:
                    entered.set()
                    try:
                        await asyncio.Event().wait()
                    finally:
                        drained.set()
                return result

        backend = Backend()
        store = ConversationStore(backend, Fernet.generate_key())
        row = await store.create(TARGET)
        work = await store.reserve(row.id, body())
        await store.start(row.id, work.token)

        async def generate():
            backend.block = True
            try:
                await asyncio.Event().wait()
            finally:
                generated.set()

        task = asyncio.create_task(store.run_with_lease(row.id, work.token, generate))
        await asyncio.wait_for(entered.wait(), 0.5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert drained.is_set() and generated.is_set()
        assert len(asyncio.all_tasks()) == 1
        assert (await store.get(row.id)).turns[-1].status == "pending"

    asyncio.run(scenario())
