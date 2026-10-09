"""對外欄位依凍結契約；內部判定不得帶原文進回應模型。"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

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
]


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


class ChatRequest(StrictModel):
    message: Annotated[str, Field(min_length=1)]
    target: Target


class ClassifyRequest(StrictModel):
    text: Annotated[str, Field(min_length=1)]


class Span(StrictModel):
    start: int = Field(ge=0)
    end: int = Field(ge=1)
    type: Literal["TW_NATIONAL_ID", "MOBILE_PHONE", "EMAIL", "CREDIT_CARD", "TAX_ID", "API_KEY", "PASSWORD"]


class ClassifyResponse(StrictModel):
    level: Level
    categories: list[Category]
    spans: list[Span]
    reason_code: Reason
    route: Route


class Source(StrictModel):
    # 與 contracts/openapi.yaml Source 同式
    url: Annotated[str, Field(max_length=2048, pattern=r"^https://[^\s/?#:@]+(:[0-9]+)?([/?#][^\s]*)?$")]
    title: Annotated[str, Field(min_length=1, max_length=300)]


class ChatResponse(ClassifyResponse):
    answer: str | None
    requested_provider: Provider
    sources: Annotated[list[Source], Field(max_length=20)]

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
