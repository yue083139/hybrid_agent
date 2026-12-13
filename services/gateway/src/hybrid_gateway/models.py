"""對外欄位依凍結契約；內部判定不得帶原文進回應模型。"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Provider = Literal["openai", "gemini", "anthropic", "ollama"]
CloudProvider = Literal["openai", "gemini", "anthropic"]
ReasoningEffort = Literal["low", "medium", "high"]
ModelTier = Literal["primary", "other"]
CURATED_MODELS = {
    "openai": {"gpt-6.1-sol": "medium"},
    "gemini": {"gemini-3.8-flash": "medium"},
    "anthropic": {"claude-sonnet-5-5": "medium"},
}
Level = Literal["SAFE", "SENSITIVE", "HIGH_RISK"]
Category = Literal["PII", "CONTRACT", "COMPANY_CONFIDENTIAL", "CREDENTIAL", "NONE"]
Route = Literal["CLOUD", "CLOUD_MASKED", "LOCAL", "BLOCK"]
Reason = Literal[
    "CREDENTIAL",
    "PROMPT_INJECTION",
    "CLASSIFIER_UNAVAILABLE",
    "CLASSIFIER_INVALID_OUTPUT",
    "CLASSIFIER_TRUNCATED",
    "MODEL_INCONSISTENT",
    "MODEL_FLAGGED",
    "SEMANTIC_RULE",
    "MASKED",
    "CLEAN",
    "UNMATCHED",
    "INPUT_TOO_LONG",
    "LOCAL_UNAVAILABLE",
    "USER_BLOCK",
    "RULES_UNAVAILABLE",
    "USER_OVERRIDE",
]
CREDENTIAL_PHRASE = "我確認送出憑證"
InstructionsStatus = Literal["NONE", "APPLIED", "APPLIED_MASKED", "WITHHELD"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Target(StrictModel):
    provider: Provider
    model: Annotated[str, Field(pattern=r"^[A-Za-z0-9._:-]{1,128}$")]
    reasoning_effort: ReasoningEffort | None = None

    @model_validator(mode="after")
    def supported_reasoning_effort(self):
        if self.reasoning_effort is None:
            return self
        curated_effort = CURATED_MODELS.get(self.provider, {}).get(self.model)
        if self.provider == "ollama" or curated_effort != self.reasoning_effort:
            raise ValueError("不支援的推理強度")
        return self


class Mark(StrictModel):
    start: int = Field(ge=0)
    end: int = Field(ge=1)
    action: Literal["MASK", "BLOCK", "ALLOW"]


class Override(StrictModel):
    # 必填：缺 mode 的舊形狀一律 422，不讓用戶端誤以為送的是 #36 語意（override-three-choices D1）。
    mode: Literal["RAW", "MASK_ALL"]
    content_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    acknowledged_reason: Reason
    acknowledged_categories: Annotated[list[Category], Field(max_length=5)]
    credential_phrase: Annotated[str, Field(max_length=32)] | None = None


def check_marks(message: str, marks: list[Mark]):
    # 碼位計（契約 N12）；重疊無法定義優先序，一律拒收。
    previous = 0
    for mark in sorted(marks, key=lambda m: (m.start, m.end)):
        if mark.start >= mark.end or mark.end > len(message) or mark.start < previous:
            raise ValueError("標記範圍不合法")
        previous = mark.end


class ChatRequest(StrictModel):
    message: Annotated[str, Field(min_length=1)]
    target: Target
    marks: Annotated[list[Mark], Field(max_length=200)] = []
    override: Override | None = None

    @model_validator(mode="after")
    def valid_review(self):
        check_marks(self.message, self.marks)
        if self.override is not None and self.target.provider == "ollama":
            raise ValueError("本地模型不需覆寫")
        return self


class ClassifyRequest(StrictModel):
    text: Annotated[str, Field(min_length=1)]


class Span(StrictModel):
    start: int = Field(ge=0)
    end: int = Field(ge=1)
    type: Literal[
        "TW_NATIONAL_ID",
        "MOBILE_PHONE",
        "EMAIL",
        "CREDIT_CARD",
        "TAX_ID",
        "API_KEY",
        "PASSWORD",
        "USER_MASK",
        "USER_BLOCK",
        "BLOCK_MASKED",
    ]


class Highlight(StrictModel):
    start: int = Field(ge=0)
    end: int = Field(ge=1)
    kind: Literal["BLOCK", "MASK", "ALLOW"]
    source: Literal[
        "RULE",
        "SEMANTIC",
        "INJECTION",
        "DENY_LIST",
        "MASK_LIST",
        "ALLOW_LIST",
        "USER_MARK",
        "MODEL_CHUNK",
        "RULES",
        "HISTORY",
        "CREDENTIAL",
        "UNJUDGED",
    ]


class ClassifyResponse(StrictModel):
    level: Level
    categories: list[Category]
    spans: list[Span]
    highlights: list[Highlight] = []
    reason_code: Reason
    route: Route


class Source(StrictModel):
    # 與 contracts/openapi.yaml Source 同式
    url: Annotated[str, Field(max_length=2048, pattern=r"^https://[^\s/?#:@]+(:[0-9]+)?([/?#][^\s]*)?$")]
    title: Annotated[str, Field(min_length=1, max_length=300)]


THINKING_LIMIT = 32000


def clip_thinking(value) -> str | None:
    # 只截不擋：超長思考若在驗證時才擋，ValidationError 會把原值開頭寫進例外訊息與日誌。
    if not isinstance(value, str) or not value:
        return None
    return value[:THINKING_LIMIT]


class ChatResponse(ClassifyResponse):
    answer: str | None
    requested_provider: Provider
    sources: Annotated[list[Source], Field(max_length=20)]
    thinking: str | None = None
    instructions_status: InstructionsStatus = "NONE"
    # 只在串流被停止時出現；未停止時連鍵都不輸出，舊資料與 JSON 端點零差異（streaming-replies D6，探針 P4）。
    stopped: Literal[True] | None = Field(default=None, exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def stopped_is_partial_answer(self):
        # 契約不變量：停止 ⇒ 路由為雲端或本地、answer 為字串、無來源。
        if self.stopped and (
            self.route not in {"CLOUD", "CLOUD_MASKED", "LOCAL"} or self.answer is None or self.sources
        ):
            raise ValueError("停止結果的路由或內容不符契約")
        return self

    @model_validator(mode="after")
    def blocked_has_no_instructions(self):
        # 契約：route BLOCK ⇒ instructions_status 恆為 NONE（custom-instructions D2）
        if self.route == "BLOCK" and self.instructions_status != "NONE":
            raise ValueError("拒絕路由不得帶指示狀態")
        return self

    @field_validator("thinking", mode="before")
    @classmethod
    def clip(cls, value):
        return clip_thinking(value)

    @model_validator(mode="after")
    def thinking_only_local(self):
        if self.route != "LOCAL":
            self.thinking = None
        return self

    @model_validator(mode="after")
    def local_routes_have_no_sources(self):
        if self.route in {"LOCAL", "BLOCK"} and self.sources:
            raise ValueError("非雲端路由不得帶來源")
        return self


class ProviderModel(StrictModel):
    id: Annotated[str, Field(pattern=r"^[A-Za-z0-9._:-]{1,128}$")]
    tier: ModelTier
    supported_reasoning_efforts: list[ReasoningEffort]
    default_reasoning_effort: ReasoningEffort | None

    @model_validator(mode="after")
    def valid_default_reasoning_effort(self):
        if len(set(self.supported_reasoning_efforts)) != len(self.supported_reasoning_efforts):
            raise ValueError("推理強度不得重複")
        if (
            self.default_reasoning_effort is not None
            and self.default_reasoning_effort not in self.supported_reasoning_efforts
        ):
            raise ValueError("預設推理強度必須在支援集合內")
        return self


class ProviderModels(StrictModel):
    provider: CloudProvider
    models: list[ProviderModel]


class ProviderConnection(StrictModel):
    provider: CloudProvider
    connected: Literal[True]
