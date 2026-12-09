"""加密單鍵 CAS；生成前後的寫入都須得到耐久確認。"""

import asyncio
import base64
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pydantic import Field, model_validator

from hybrid_gateway.conversation_models import ContextUsage, Conversation, ConversationChat, ConversationTurn
from hybrid_gateway.history_errors import HistoryError
from hybrid_gateway.models import ChatResponse, StrictModel, Target, check_marks

LEASE_RENEW_INTERVAL = 60
RETENTION_OPTIONS = (30, 90, 365)
DAY = 86400


class RetentionEnvelope(StrictModel):
    version: Literal[1] = 1
    retention_days: Literal[30, 90, 365] | None
    revision: int = Field(ge=1, strict=True)


@dataclass
class RetentionState:
    days: int | None
    revision: int
    raw: bytes | None = field(default=None, repr=False)


@dataclass
class SweepResult:
    deleted: int = 0
    skipped: int = 0
    failed: bool = False


class Expired(HistoryError):
    """到期會話對外與不存在無異；分出子類只為讓列表與匯出略過而非整次失敗。"""

    def __init__(self):
        super().__init__("CONVERSATION_NOT_FOUND")


class Reservation(StrictModel):
    request_id: str
    token: str
    phase: Literal["reserved", "started"]
    lease: float = Field(ge=0)


class Envelope(StrictModel):
    version: Literal[1] = 1
    conversation_id: str
    conversation: Conversation
    reservation: Reservation | None = None

    @model_validator(mode="after")
    def coherent(self):
        c = self.conversation
        if (
            c.id != self.conversation_id
            or c.created_at.tzinfo is None
            or c.updated_at.tzinfo is None
            or c.updated_at < c.created_at
        ):
            raise ValueError("會話綁定或時間不符")
        ids = [t.request_id for t in c.turns]
        if len(set(ids)) != len(ids) or any(t.created_at.tzinfo is None for t in c.turns):
            raise ValueError("輪次不符")
        if any(a.created_at > b.created_at for a, b in zip(c.turns, c.turns[1:], strict=False)):
            raise ValueError("順序不符")
        for turn in c.turns:
            if turn.created_at < c.created_at or turn.created_at > c.updated_at:
                raise ValueError("輪次時間不符")
            if turn.result is not None and (
                turn.result.requested_provider != turn.target.provider
                or any(not 0 <= span.start < span.end <= len(turn.message) for span in turn.result.spans)
            ):
                raise ValueError("輪次結果不符")
        pending = [t for t in c.turns if t.status == "pending"]
        if self.reservation:
            if (
                len(pending) != 1
                or pending[-1].request_id != self.reservation.request_id
                or c.pending_request_id != self.reservation.request_id
            ):
                raise ValueError("保留狀態不符")
        elif pending or c.pending_request_id is not None:
            raise ValueError("保留狀態不符")
        return self


@dataclass
class Work:
    conversation: Conversation = field(repr=False)
    turn: ConversationTurn = field(repr=False)
    token: str | None = None


class ConversationStore:
    def __init__(self, backend, key: bytes, *, clock=time.time):
        self.backend = backend
        self.clock = clock
        try:
            raw = base64.urlsafe_b64decode(key)
            if len(raw) != 32:
                raise ValueError()
            derived = HKDF(
                algorithm=hashes.SHA256(), length=32, salt=None, info=b"hybrid_agent/history/v1"
            ).derive(raw)
            self.cipher = Fernet(base64.urlsafe_b64encode(derived))
        except Exception:
            raise HistoryError("HISTORY_KEY_UNAVAILABLE") from None

    @staticmethod
    def key(cid):
        return "history:v1:conversation:" + cid.lower()

    def now(self):
        return datetime.fromtimestamp(self.clock(), UTC)

    def encode(self, envelope):
        try:
            payload = Envelope.model_validate(envelope.model_dump()).model_dump_json().encode("utf-8")
        except Exception:
            raise HistoryError("HISTORY_CORRUPT") from None
        if len(payload) > 2 * 1024 * 1024:
            raise HistoryError("HISTORY_LIMIT")
        return self.cipher.encrypt(payload)

    async def retention(self):
        raw = await self.backend.read_setting()
        if raw is None:
            return RetentionState(None, 0)
        data = self.decode_setting(raw)
        return RetentionState(data.retention_days, data.revision, raw)

    def decode_setting(self, raw):
        try:
            if len(raw) > 4096:
                raise ValueError()
            return RetentionEnvelope.model_validate_json(self.cipher.decrypt(raw))
        except Exception:
            raise HistoryError("HISTORY_CORRUPT") from None

    async def set_retention(self, days, expected_revision, *, acknowledge):
        if days is not None and days not in RETENTION_OPTIONS:
            raise ValueError("保留期限不在選項內")
        state = await self.retention()
        if state.revision != expected_revision:
            raise HistoryError("REVISION_CONFLICT")
        shortening = days is not None and (state.days is None or days < state.days)
        if shortening and not acknowledge:
            raise HistoryError("HISTORY_CONFIRMATION_REQUIRED")
        envelope = RetentionEnvelope(retention_days=days, revision=state.revision + 1)
        value = self.cipher.encrypt(envelope.model_dump_json().encode("utf-8"))
        if not await self.backend.write_setting(value, state.raw):
            raise HistoryError("REVISION_CONFLICT")
        return RetentionState(days, envelope.revision, value)

    def expired(self, envelope, days):
        if days is None:
            return False
        r = envelope.reservation
        # 只有租約仍有效才免到期；逾期的 reserved 也要能到期（D2，提案輪架構 M3）。
        if r is not None and self.clock() < r.lease:
            return False
        c = envelope.conversation
        settled = [t.created_at for t in c.turns if t.status != "pending"]
        # 不用 updated_at：改名與 lease 修復都會推進它（探針 updated_at_moves_on_rename）。
        last = max([c.created_at, *settled])
        return last.timestamp() < self.clock() - days * DAY

    def decode(self, cid, value):
        try:
            if len(value) > 3 * 1024 * 1024:
                raise ValueError()
            envelope = Envelope.model_validate_json(self.cipher.decrypt(value))
            if envelope.conversation_id != cid.lower():
                raise ValueError()
        except Exception:
            raise HistoryError("HISTORY_CORRUPT") from None
        return envelope

    async def load(self, cid, *, days=None, check_expiry=True):
        value = await self.backend.read(self.key(cid))
        if value is None:
            raise HistoryError("CONVERSATION_NOT_FOUND")
        envelope = self.decode(cid, value)
        if check_expiry:
            if days is None:
                days = (await self.retention()).days
            # 到期即不可讀、不可續聊、不可出境，不論物理刪除是否成功（D3）。
            if self.expired(envelope, days):
                raise Expired()
        return envelope, value

    async def save(self, envelope, previous):
        envelope.conversation.revision += 1
        envelope.conversation.updated_at = self.now()
        value = self.encode(envelope)
        if not await self.backend.write(self.key(envelope.conversation_id), value, previous):
            if await self.backend.read(self.key(envelope.conversation_id)) is None:
                raise HistoryError("CONVERSATION_NOT_FOUND")
            raise HistoryError("REVISION_CONFLICT")

    async def create(self, target: Target):
        for _ in range(8):
            keys = await self.backend.keys()
            if len(keys) > 128:
                raise HistoryError("HISTORY_CORRUPT")
            snapshot = {}
            titles = set()
            for key in keys:
                envelope, value = await self.load(
                    key.removeprefix("history:v1:conversation:"), check_expiry=False
                )
                snapshot[key] = value
                titles.add(envelope.conversation.title)
            ordinal = 1
            while f"新對話 {ordinal}" in titles:
                ordinal += 1
            c = Conversation(
                id=str(uuid4()),
                title=f"新對話 {ordinal}",
                target=target,
                revision=0,
                created_at=self.now(),
                updated_at=self.now(),
                pending_request_id=None,
                turns=[],
            )
            e = Envelope(conversation_id=c.id, conversation=c)
            # 名稱集合與建立必須同一快照，避免另一請求建立或改名後重名。
            if await self.backend.write(self.key(c.id), self.encode(e), None, snapshot=snapshot):
                return c
        raise HistoryError("REVISION_CONFLICT")

    async def get(self, cid, *, days=None):
        e, old = await self.load(cid, days=days)
        r = e.reservation
        if r and r.phase == "started" and self.clock() >= r.lease:
            turn = next(t for t in e.conversation.turns if t.request_id == r.request_id)
            turn.status = "unknown"
            turn.error_code = "REQUEST_OUTCOME_UNKNOWN"
            e.reservation = None
            e.conversation.pending_request_id = None
            await self.save(e, old)
        return e.conversation

    async def list(self):
        keys = await self.backend.keys()
        if len(keys) > 128:
            raise HistoryError("HISTORY_CORRUPT")
        days = (await self.retention()).days
        rows = []
        for key in keys:
            try:
                rows.append(await self.get(key.removeprefix("history:v1:conversation:"), days=days))
            except Expired:
                continue
        return sorted(rows, key=lambda c: (-c.updated_at.timestamp(), c.id))

    async def visible(self):
        """匯出用：全部未到期會話；任一讀取失敗整次失敗（D7）。"""
        keys = await self.backend.keys()
        days = (await self.retention()).days
        rows = []
        for key in keys:
            try:
                e, _ = await self.load(key.removeprefix("history:v1:conversation:"), days=days)
            except Expired:
                continue
            rows.append(e.conversation)
        return sorted(rows, key=lambda c: (c.created_at.timestamp(), c.id))

    async def sweep(self):
        result = SweepResult()
        try:
            state = await self.retention()
            if state.days is None:
                return result
            for key in await self.backend.keys():
                value = await self.backend.read(key)
                if value is None:
                    continue
                try:
                    envelope = self.decode(key.removeprefix("history:v1:conversation:"), value)
                except HistoryError:
                    result.failed = True
                    continue
                if not self.expired(envelope, state.days):
                    continue
                try:
                    if await self.backend.sweep_delete(key, value, state.raw):
                        result.deleted += 1
                    else:
                        result.skipped += 1
                except HistoryError:
                    result.failed = True
        except HistoryError:
            result.failed = True
        return result

    async def update(self, cid, revision, *, title=None, target=None):
        e, old = await self.load(cid)
        if e.conversation.revision != revision:
            raise HistoryError("REVISION_CONFLICT")
        if e.reservation:
            raise HistoryError("CONVERSATION_BUSY")
        if title is not None:
            e.conversation.title = title
        if target is not None:
            e.conversation.target = target
        await self.save(e, old)
        return e.conversation

    async def update_marks(self, cid, request_id, revision, marks):
        """只改已完成輪次的 revised_marks；不動 result、不觸發判定或出境。標記不合法時拋 ValueError。"""
        e, old = await self.load(cid)
        if e.conversation.revision != revision:
            raise HistoryError("REVISION_CONFLICT")
        if e.reservation:
            raise HistoryError("CONVERSATION_BUSY")
        turn = next((t for t in e.conversation.turns if t.request_id == request_id), None)
        if turn is None:
            raise HistoryError("TURN_NOT_FOUND")
        if turn.status != "completed":
            raise HistoryError("TURN_NOT_COMPLETED")
        check_marks(turn.message, marks)
        turn.revised_marks = list(marks)
        await self.save(e, old)
        return e.conversation

    async def delete(self, cid, revision):
        e, old = await self.load(cid)
        if e.conversation.revision != revision:
            raise HistoryError("REVISION_CONFLICT")
        if not await self.backend.write(self.key(cid), None, old):
            raise HistoryError("REVISION_CONFLICT")

    async def reserve(self, cid, body: ConversationChat):
        await self.get(cid)
        e, old = await self.load(cid)
        c = e.conversation
        found = next((t for t in c.turns if t.request_id == body.request_id.lower()), None)
        if found:
            if found.message != body.message or found.target != body.target or found.marks != body.marks:
                raise HistoryError("REQUEST_CONFLICT")
            if found.status == "completed":
                # 讀得到不代表前次已取得耐久確認；同密文 CAS 再確認且不改 revision。
                if not await self.backend.write(self.key(cid), old, old):
                    if await self.backend.read(self.key(cid)) is None:
                        raise HistoryError("CONVERSATION_NOT_FOUND")
                    raise HistoryError("REVISION_CONFLICT")
                return Work(c, found)
            if found.status in {"failed", "unknown"}:
                raise HistoryError(found.error_code)
            if (
                e.reservation is None
                or self.clock() < e.reservation.lease
                or e.reservation.phase == "started"
            ):
                raise HistoryError("CONVERSATION_BUSY")
        else:
            if e.reservation:
                raise HistoryError("CONVERSATION_BUSY")
            if c.revision != body.expected_revision:
                raise HistoryError("REVISION_CONFLICT")
            if len(c.turns) >= 100:
                raise HistoryError("HISTORY_LIMIT")
            found = ConversationTurn(
                request_id=body.request_id.lower(),
                message=body.message,
                target=body.target,
                marks=body.marks,
                status="pending",
                result=None,
                context=None,
                error_code=None,
                created_at=self.now(),
            )
            c.turns.append(found)
        token = str(uuid4())
        e.reservation = Reservation(
            request_id=found.request_id, token=token, phase="reserved", lease=self.clock() + 300
        )
        c.pending_request_id = found.request_id
        c.target = body.target
        await self.save(e, old)
        return Work(c, found, token)

    def owns(self, e, token):
        r = e.reservation
        if r is None or r.token != token or self.clock() >= r.lease:
            raise HistoryError("REQUEST_OUTCOME_UNKNOWN")
        return next(t for t in e.conversation.turns if t.request_id == r.request_id)

    async def start(self, cid, token):
        e, old = await self.load(cid)
        self.owns(e, token)
        if e.reservation.phase != "reserved":
            raise HistoryError("REQUEST_OUTCOME_UNKNOWN")
        e.reservation.phase = "started"
        await self.save(e, old)

    async def renew(self, cid, token):
        e, old = await self.load(cid)
        self.owns(e, token)
        if e.reservation.phase != "started":
            raise HistoryError("REQUEST_OUTCOME_UNKNOWN")
        e.reservation.lease = self.clock() + 300
        # 心跳只續內部保留，不改使用者可見的版本與訊息。
        if not await self.backend.write(self.key(cid), self.encode(e), old):
            if await self.backend.read(self.key(cid)) is None:
                raise HistoryError("CONVERSATION_NOT_FOUND")
            raise HistoryError("REVISION_CONFLICT")

    async def run_with_lease(self, cid, token, operation):
        await self.renew(cid, token)

        async def heartbeat():
            while True:
                await asyncio.sleep(LEASE_RENEW_INTERVAL)
                await self.renew(cid, token)

        generation = asyncio.create_task(operation())
        pulse = asyncio.create_task(heartbeat())
        try:
            done, _ = await asyncio.wait({generation, pulse}, return_when=asyncio.FIRST_COMPLETED)
            # 同時就緒時先檢查續期，避免耐久失敗被生成成功掩蓋。
            if pulse in done:
                await pulse
            return await generation
        finally:
            generation.cancel()
            pulse.cancel()
            await asyncio.gather(generation, pulse, return_exceptions=True)

    async def complete(self, cid, token, result: ChatResponse, context: ContextUsage):
        e, old = await self.load(cid)
        turn = self.owns(e, token)
        if e.reservation.phase != "started":
            raise HistoryError("REQUEST_OUTCOME_UNKNOWN")
        turn.status = "completed"
        turn.result = result
        turn.context = context
        e.reservation = None
        e.conversation.pending_request_id = None
        try:
            await self.save(e, old)
        except HistoryError as error:
            # 此處 HISTORY_LIMIT 只來自加密前長度檢查或 update 腳本內 SET 遇 OOM，兩者確定未寫入才可標失敗；
            # 其他錯誤寫入結果不確定，留給租約到期轉 REQUEST_OUTCOME_UNKNOWN（design D2）。
            if error.code == "HISTORY_LIMIT":
                try:
                    await self.fail(cid, token, "HISTORY_LIMIT")
                except HistoryError:
                    pass
            raise
        return Work(e.conversation, turn)

    async def fail(self, cid, token, code):
        e, old = await self.load(cid)
        turn = self.owns(e, token)
        turn.status = "unknown" if code == "REQUEST_OUTCOME_UNKNOWN" else "failed"
        turn.error_code = code
        e.reservation = None
        e.conversation.pending_request_id = None
        await self.save(e, old)
