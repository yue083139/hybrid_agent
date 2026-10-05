"""對外欄位依凍結契約；內部判定不得帶原文進回應模型。"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Provider = Literal["openai", "gemini", "anthropic", "ollama"]
CloudProvider = Literal["openai", "gemini", "anthropic"]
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


class ChatResponse(ClassifyResponse):
    answer: str | None
    requested_provider: Provider


class ProviderModel(StrictModel):
    id: Annotated[str, Field(pattern=r"^[A-Za-z0-9._:-]{1,128}$")]


class ProviderModels(StrictModel):
    provider: Literal["openai"]
    models: list[ProviderModel]


class ProviderConnection(StrictModel):
    provider: Literal["openai"]
    connected: Literal[True]
