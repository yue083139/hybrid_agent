"""history-data-controls 驗收共用的合成夾具；只用合成文字，不碰真資料根與 Redis。"""

import base64
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
from controls_helpers import ALLOW
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from history_helpers import MemoryBackend
from pydantic import SecretStr
from test_openai_endpoints import local_handler

from hybrid_gateway import egress
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.conversation_models import ContextUsage, Conversation, ConversationTurn
from hybrid_gateway.history import ConversationStore, Envelope
from hybrid_gateway.models import ChatResponse, Highlight, Mark, Span, Target
from hybrid_gateway.providers import ProviderAnswer
from hybrid_gateway.vault import Vault

DAY = 86400
T0 = datetime(2026, 1, 1, tzinfo=UTC).timestamp()
CLOUD = Target(provider="openai", model="synthetic")
LOCAL = Target(provider="ollama", model="synthetic")
# 合成敏感字串：格式像真資料，但不是任何真人的值。
NATIONAL_ID = "A" + "1" * 9
PHONE = "09" + "0" * 8
EMAIL = "demo@example.test"
SECRET_WORD = "藍" + "鯨"


class Clock:
    def __init__(self, value=T0):
        self.value = value

    def __call__(self):
        return self.value

    def advance(self, days):
        self.value += days * DAY


def new_store(clock=None):
    backend = MemoryBackend()
    store = ConversationStore(backend, base64.urlsafe_b64encode(b"\1" * 32), clock=clock or Clock())
    return store, backend


def result(message, *, level="SAFE", route="CLOUD", reason="CLEAN", spans=(), highlights=(), target=CLOUD):
    return ChatResponse(
        level=level,
        categories=["PII"] if level != "SAFE" else [],
        spans=list(spans),
        highlights=list(highlights),
        reason_code=reason,
        route=route,
        answer="合成回答",
        requested_provider=target.provider,
        sources=[],
        thinking="合成思考" if route == "LOCAL" else None,
    )


def turn(message, *, at, answer="合成回答", status="completed", marks=(), target=CLOUD, **kw):
    response = None
    if status == "completed":
        response = result(message, target=target, **kw)
        response.answer = answer
    return ConversationTurn(
        request_id=str(uuid4()),
        message=message,
        target=target,
        marks=list(marks),
        status=status,
        result=response,
        context=ContextUsage(included_turns=0, omitted_turns=0, input_characters=1)
        if status == "completed"
        else None,
        error_code=None if status in {"completed", "pending"} else "PROVIDER_ERROR",
        created_at=at,
    )


def put(store, backend, turns, *, created, title="新對話 1", reservation=None):
    """直接寫入合成 envelope；時間由呼叫者給，不經生成流程。"""
    when = datetime.fromtimestamp(created, UTC)
    last = max([when, *[t.created_at for t in turns]])
    pending = next((t.request_id for t in turns if t.status == "pending"), None)
    c = Conversation(
        id=str(uuid4()),
        title=title,
        target=CLOUD,
        revision=1,
        created_at=when,
        updated_at=last,
        pending_request_id=pending,
        turns=turns,
    )
    e = Envelope(conversation_id=c.id, conversation=c, reservation=reservation)
    backend.values[store.key(c.id)] = store.encode(e)
    return c


def at(timestamp):
    return datetime.fromtimestamp(timestamp, UTC)


def app_client(store, tmp_path, monkeypatch, *, data_dir=None, calls=None, history=True):
    calls = calls if calls is not None else []

    async def provider(*args, **kwargs):
        calls.append(args[2])
        return ProviderAnswer(text="合成助手回答", sources=[])

    monkeypatch.setattr(egress, "call_provider", provider)
    monkeypatch.setattr(egress, "get_secret", lambda *a, **kw: SecretStr("sk-" + "0" * 24))
    settings = Settings(_env_file=None, high_risk_action="BLOCK", data_dir=data_dir or tmp_path / "data")
    app = create_app(
        web_dist=None,
        history=store if history else None,
        vault=Vault(tmp_path / "vault.db", Fernet.generate_key()),
        settings=settings,
        ollama_transport=httpx.MockTransport(local_handler("safe")),
    )
    if not history:
        app.state.history_backend = store.backend
    # 本 helper 不跑 lifespan；provider-controls 初值為不可用態，這裡以固定出廠快照代替載入。
    app.state.provider_controls = ALLOW
    return TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1234)), calls


def chat_body(revision, message="合成問題", target=CLOUD):
    return {
        "request_id": str(uuid4()),
        "expected_revision": revision,
        "message": message,
        "target": target.model_dump(),
    }


__all__ = [
    "CLOUD",
    "DAY",
    "EMAIL",
    "LOCAL",
    "NATIONAL_ID",
    "PHONE",
    "SECRET_WORD",
    "T0",
    "Clock",
    "Highlight",
    "Mark",
    "Span",
    "app_client",
    "at",
    "chat_body",
    "new_store",
    "put",
    "timedelta",
    "turn",
]
