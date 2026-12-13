"""批准的會話契約；內部 lease 與密文不進公開回應。"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, JsonValue, field_validator, model_validator

from hybrid_gateway.models import ChatResponse, Mark, Override, StrictModel, Target, check_marks

UUIDText = Annotated[
    str, Field(pattern=r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
]
Revision = Annotated[int, Field(ge=0, strict=True)]
ErrorCode = Literal[
    "ORIGIN_REJECTED",
    "UNSUPPORTED_MEDIA_TYPE",
    "VAULT_UNAVAILABLE",
    "KEY_NOT_CONFIGURED",
    "PROVIDER_ERROR",
    "NOT_READY",
    "CONVERSATION_NOT_FOUND",
    "REVISION_CONFLICT",
    "CONVERSATION_BUSY",
    "REQUEST_CONFLICT",
    "REQUEST_OUTCOME_UNKNOWN",
    "CONTEXT_LIMIT",
    "HISTORY_LIMIT",
    "HISTORY_UNAVAILABLE",
    "HISTORY_KEY_UNAVAILABLE",
    "HISTORY_CORRUPT",
    "OVERRIDE_STALE",
    "OVERRIDE_CONFIRMATION_REQUIRED",
    "PROVIDER_DISABLED",
    "PROVIDER_CONTROLS_UNAVAILABLE",
    "LOCAL_UNAVAILABLE",
]
Marks = Annotated[list[Mark], Field(max_length=200)]


class ContextUsage(StrictModel):
    included_turns: Annotated[int, Field(ge=0, le=8, strict=True)]
    omitted_turns: Annotated[int, Field(ge=0, strict=True)]
    input_characters: Annotated[int, Field(ge=0, le=12000, strict=True)]


class ConversationCreate(StrictModel):
    target: Target


class ConversationUpdate(StrictModel):
    expected_revision: Revision
    title: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    target: Target | None = None

    @field_validator("title")
    @classmethod
    def trim_title(cls, value):
        if value is None:
            raise ValueError("名稱不得為空")
        value = value.strip()
        if not value:
            raise ValueError("名稱不得為空")
        return value

    @model_validator(mode="after")
    def nonempty(self):
        if not {"title", "target"} & self.model_fields_set or (
            "target" in self.model_fields_set and self.target is None
        ):
            raise ValueError("缺少更新欄位")
        return self


class ConversationChat(StrictModel):
    request_id: UUIDText
    expected_revision: Revision
    message: Annotated[str, Field(min_length=1, max_length=11000)]
    target: Target
    marks: Marks = []
    override: Override | None = None

    @model_validator(mode="after")
    def valid_review(self):
        check_marks(self.message, self.marks)
        if self.override is not None and self.target.provider == "ollama":
            raise ValueError("本地模型不需覆寫")
        return self


class ConversationTurn(StrictModel):
    request_id: UUIDText
    message: Annotated[str, Field(min_length=1, max_length=11000)]
    target: Target
    # 只存位置與動作；覆寫不隨輪次保存（block-review-rules D7）。
    marks: Marks = []
    # 事後修改只寫這裡；marks 保持送出時原值，冪等比對與內容雜湊只看 marks（override-three-choices UI4）。
    revised_marks: Marks | None = None
    status: Literal["pending", "completed", "failed", "unknown"]
    result: ChatResponse | None
    context: ContextUsage | None
    error_code: ErrorCode | None
    created_at: datetime

    @model_validator(mode="after")
    def legacy_credential_source(self):
        # #36 時期憑證標示存成 RULE＋BLOCK（只有憑證會產生此組合）；讀出時改回 CREDENTIAL，前端不推斷（D10）。
        if self.result is not None and any(
            h.source == "RULE" and h.kind == "BLOCK" for h in self.result.highlights
        ):
            self.result.highlights = [
                h.model_copy(update={"source": "CREDENTIAL"})
                if h.source == "RULE" and h.kind == "BLOCK"
                else h
                for h in self.result.highlights
            ]
        return self

    @model_validator(mode="after")
    def valid_state(self):
        check_marks(self.message, self.marks)
        if self.revised_marks is not None:
            check_marks(self.message, self.revised_marks)
        if self.status == "completed" and (
            self.result is None or self.context is None or self.error_code is not None
        ):
            raise ValueError("完成狀態不符")
        if self.status == "pending" and (self.result is not None or self.error_code is not None):
            raise ValueError("處理狀態不符")
        if self.status in {"failed", "unknown"} and (self.result is not None or self.error_code is None):
            raise ValueError("失敗狀態不符")
        return self


class TurnMarksUpdate(StrictModel):
    expected_revision: Revision
    marks: Marks


class ConversationSummary(StrictModel):
    id: UUIDText
    title: Annotated[str, Field(min_length=1, max_length=80)]
    target: Target
    revision: Revision
    created_at: datetime
    updated_at: datetime
    pending_request_id: UUIDText | None


class Conversation(ConversationSummary):
    turns: Annotated[list[ConversationTurn], Field(max_length=100)]


class ConversationList(StrictModel):
    conversations: Annotated[list[ConversationSummary], Field(max_length=128)]


class ConversationChatResponse(StrictModel):
    conversation_id: UUIDText
    revision: Revision
    turn: ConversationTurn


class RetentionUpdate(StrictModel):
    retention_days: Literal[30, 90, 365] | None
    expected_revision: Revision
    # 縮短期限時必須為 JSON true；不用 bool 以免寬鬆轉換收下 "yes"、1、"on"；語意檢查以 `is True`
    # 回固定 HISTORY_CONFIRMATION_REQUIRED（history-data-controls D11、實作輪 P3）。
    acknowledge_deletion: JsonValue = None


class PurgeRequest(StrictModel):
    # 不以 Literal 驗證：錯字須回固定 HISTORY_CONFIRMATION_REQUIRED，而非回顯欄位的 422。
    confirmation: Annotated[str, Field(max_length=64)] | None = None


class ExportRequest(StrictModel):
    mode: Literal["masked", "original"]
    # 同 acknowledge_deletion：只有 JSON true 算確認。
    confirm_plaintext: JsonValue = None
