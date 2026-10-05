"""只有 egress 可呼叫；固定目的地、不重試、不回傳上游錯誤。"""

import asyncio
import logging
import re
from contextlib import AsyncExitStack, asynccontextmanager
from enum import Enum
from typing import get_args, get_origin

import httpx
import httpx2
from anthropic import AsyncAnthropic
from google import genai
from google.genai import types
from openai import AsyncOpenAI
from pydantic import BaseModel, SecretStr

# SDK 診斷可能含請求或回應本體；本產品只保留 gateway 的請求 metadata。
for _namespace in ("openai", "anthropic", "google_genai"):
    _sdk_log = logging.getLogger(_namespace)
    _sdk_log.handlers.clear()
    _sdk_log.addHandler(logging.NullHandler())
    _sdk_log.propagate = False
    _sdk_log.setLevel(logging.CRITICAL + 1)
CHAT_TIMEOUT = 60
METADATA_TIMEOUT = 10
MAX_MODEL_PAGES = 20
MODEL_PAGE_SIZE = 100


def _http_client():
    return httpx2.AsyncClient(
        trust_env=False, follow_redirects=False, timeout=httpx2.Timeout(60.0, connect=10.0)
    )


def _client(api_key: SecretStr):
    if not isinstance(api_key, SecretStr) or len(api_key.get_secret_value()) < 20:
        raise RuntimeError("PROVIDER_ERROR")
    client = AsyncOpenAI(
        api_key=api_key.get_secret_value(),
        base_url="https://api.openai.com/v1",
        max_retries=0,
        http_client=_http_client(),
    )
    # 建構式的 None 會讀取環境；建立後清除，避免使用另一專案的帳號設定。
    client.organization = None
    client.project = None
    return client


async def call_provider(provider: str, model: str, message: str, api_key: SecretStr) -> str:
    try:
        if provider in {"gemini", "anthropic"}:
            return await _additional_chat(provider, model, message, api_key)
        if provider != "openai":
            raise ValueError()
        async with asyncio.timeout(CHAT_TIMEOUT), _client(api_key) as client:
            # model 不經內容分類；只接受帳號真清單中的 ID，不能讓它成為任意文字出境欄位。
            ids = _model_ids(await client.models.list(), api_key)
            if model not in ids:
                raise ValueError()
            result = await client.responses.create(
                model=model, input=message, store=False, stream=False, max_output_tokens=4096
            )
        text = result.output_text
        if (
            result.status != "completed"
            or not isinstance(text, str)
            or not text.strip()
            or api_key.get_secret_value() in text
        ):
            raise ValueError()
        return text
    except Exception:
        raise RuntimeError("PROVIDER_ERROR") from None


async def list_provider_models(provider: str, api_key: SecretStr) -> list[str]:
    try:
        if provider in {"gemini", "anthropic"}:
            async with asyncio.timeout(METADATA_TIMEOUT), _additional_client(provider, api_key) as client:
                return await _additional_model_ids(client, provider, api_key)
        if provider != "openai":
            raise ValueError()
        async with asyncio.timeout(METADATA_TIMEOUT), _client(api_key) as client:
            page = await client.models.list()
        return _model_ids(page, api_key)
    except Exception:
        raise RuntimeError("PROVIDER_ERROR") from None


def _model_ids(page, api_key: SecretStr) -> list[str]:
    ids = []
    for item in page.data:
        if not isinstance(item.id, str) or api_key.get_secret_value() in item.id:
            raise ValueError()
        if re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", item.id):
            ids.append(item.id)
    return sorted(set(ids))


def _gemini_http_client():
    return httpx.AsyncClient(
        trust_env=False,
        follow_redirects=False,
        timeout=httpx.Timeout(60.0, connect=10.0),
        event_hooks={"response": [_validate_gemini_model_response]},
    )


async def _validate_gemini_model_response(response):
    path = response.request.url.path
    is_models = response.request.method == "GET" and path == "/v1beta/models"
    is_chat = response.request.method == "POST" and path.endswith(":generateContent")
    if not response.is_success or not (is_models or is_chat):
        return
    try:
        await response.aread()
        raw_page = response.json()
        if not isinstance(raw_page, dict):
            raise ValueError()
        if is_models:
            items = raw_page["models"]
            token = raw_page.get("nextPageToken")
            if not isinstance(items, list) or (token is not None and not isinstance(token, str)):
                raise ValueError()
            for item in items:
                if (
                    not isinstance(item, dict)
                    or not isinstance(item.get("name"), str)
                    or not isinstance(item.get("supportedGenerationMethods", []), list)
                    or any(
                        not isinstance(action, str)
                        for action in item.get("supportedGenerationMethods", [])
                    )
                ):
                    raise ValueError()
        else:
            _validate_enum_fields(raw_page, types.GenerateContentResponse)
    except Exception:
        raise RuntimeError("PROVIDER_ERROR") from None


def _validate_enum_fields(value, annotation):
    if value is None:
        return
    branches = get_args(annotation)
    enum_types = [branch for branch in branches if _subclass(branch, Enum)]
    if _subclass(annotation, Enum):
        enum_types = [annotation]
    if enum_types:
        if isinstance(value, str):
            if not any(
                value.upper() == member.value.upper() for enum_type in enum_types for member in enum_type
            ):
                raise ValueError()
            return
    list_branch = next((branch for branch in branches if get_origin(branch) is list), None)
    if get_origin(annotation) is list:
        list_branch = annotation
    if list_branch is not None:
        if not isinstance(value, list):
            raise ValueError()
        element_type = get_args(list_branch)[0]
        for item in value:
            _validate_enum_fields(item, element_type)
        return
    model_types = [branch for branch in branches if _subclass(branch, BaseModel)]
    if _subclass(annotation, BaseModel):
        model_types = [annotation]
    if model_types and isinstance(value, dict):
        for name, field in model_types[0].model_fields.items():
            keys = (field.alias, field.serialization_alias, name)
            field_value = next((value[key] for key in keys if key and key in value), None)
            if field_value is not None:
                _validate_enum_fields(field_value, field.annotation)


def _subclass(candidate, parent):
    try:
        return isinstance(candidate, type) and issubclass(candidate, parent)
    except TypeError:
        return False


@asynccontextmanager
async def _additional_client(provider, api_key):
    if not isinstance(api_key, SecretStr) or len(api_key.get_secret_value()) < 20:
        raise ValueError()
    async with AsyncExitStack() as stack:
        if provider == "anthropic":
            transport = await stack.enter_async_context(_http_client())
            client = await stack.enter_async_context(
                AsyncAnthropic(
                    api_key=api_key.get_secret_value(),
                    base_url="https://api.anthropic.com",
                    max_retries=0,
                    http_client=transport,
                )
            )
            yield client
        else:
            # 兩個 transport 都明確傳入；SDK 不得另建預設環境代理 client。
            sync_transport = stack.enter_context(httpx.Client(trust_env=False, follow_redirects=False))
            transport = await stack.enter_async_context(_gemini_http_client())
            sdk = genai.Client(
                api_key=api_key.get_secret_value(),
                vertexai=False,
                http_options=types.HttpOptions(
                    base_url="https://generativelanguage.googleapis.com",
                    api_version="v1beta",
                    timeout=60000,
                    retry_options=types.HttpRetryOptions(attempts=1),
                    httpx_client=sync_transport,
                    httpx_async_client=transport,
                ),
            )
            try:
                yield sdk.aio
            finally:
                try:
                    await sdk.aio.aclose()
                finally:
                    sdk.close()


async def _additional_model_ids(client, provider, api_key):
    ids = []
    token = None
    seen = set()
    key = api_key.get_secret_value()
    for _ in range(MAX_MODEL_PAGES):
        if provider == "gemini":
            page = await client.models.list(
                config=types.ListModelsConfig(page_size=MODEL_PAGE_SIZE, page_token=token)
            )
            items = page.page
            next_token = page.config.get("page_token")
        else:
            page = await client.models.list(limit=MODEL_PAGE_SIZE, **({"after_id": token} if token else {}))
            items = page.data
            if not isinstance(page.has_more, bool):
                raise ValueError()
            next_token = page.last_id if page.has_more else None
            if page.has_more and not next_token:
                raise ValueError()
        if not isinstance(items, list) or len(items) > MODEL_PAGE_SIZE:
            raise ValueError()
        for item in items:
            value = item.name if provider == "gemini" else item.id
            if not isinstance(value, str) or key in value:
                raise ValueError()
            if provider == "gemini":
                if not value.startswith("models/") or "generateContent" not in (item.supported_actions or []):
                    continue
                value = value.removeprefix("models/")
            if re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", value):
                ids.append(value)
        if next_token is None or next_token == "":
            return sorted(set(ids))
        if (
            not isinstance(next_token, str)
            or len(next_token) > 4096
            or key in next_token
            or next_token in seen
        ):
            raise ValueError()
        seen.add(next_token)
        token = next_token
    raise ValueError()


async def _additional_chat(provider, model, message, api_key):
    async with asyncio.timeout(CHAT_TIMEOUT), _additional_client(provider, api_key) as client:
        if model not in await _additional_model_ids(client, provider, api_key):
            raise ValueError()
        if provider == "gemini":
            result = await client.models.generate_content(
                model=model,
                contents=message,
                config=types.GenerateContentConfig(
                    max_output_tokens=4096,
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                ),
            )
            text = _gemini_text(result)
        else:
            result = await client.messages.create(
                model=model, max_tokens=4096, stream=False, messages=[{"role": "user", "content": message}]
            )
            text = _anthropic_text(result)
        if not isinstance(text, str) or not text.strip() or api_key.get_secret_value() in text:
            raise ValueError()
        return text


def _anthropic_text(result):
    if result.stop_reason != "end_turn" or not result.content:
        raise ValueError()
    output = []
    for part in result.content:
        if part.type == "text":
            if not isinstance(getattr(part, "text", None), str):
                raise ValueError()
            output.append(part.text)
        elif part.type == "thinking":
            # 新模型預設可能含思考區塊；只驗型別，不將內容或簽章進入答案。
            if not all(isinstance(getattr(part, field, None), str) for field in ("thinking", "signature")):
                raise ValueError()
        elif part.type == "redacted_thinking":
            if not isinstance(getattr(part, "data", None), str):
                raise ValueError()
        else:
            raise ValueError()
    return "".join(output)


def _gemini_text(result):
    if not result.candidates or len(result.candidates) != 1:
        raise ValueError()
    candidate = result.candidates[0]
    if (
        candidate.finish_reason != types.FinishReason.STOP
        or not candidate.content
        or not candidate.content.parts
    ):
        raise ValueError()
    if result.prompt_feedback and result.prompt_feedback.block_reason:
        raise ValueError()
    if any(rating.blocked for rating in (candidate.safety_ratings or [])):
        raise ValueError()
    output = []
    for part in candidate.content.parts:
        # 不使用 SDK .text 的寬鬆聚合；工具、非文字及思考輸出不能混進正式回答。
        if set(part.model_dump(exclude_none=True)) - {"text", "thought", "thought_signature"}:
            raise ValueError()
        if not isinstance(part.text, str):
            raise ValueError()
        if not part.thought:
            output.append(part.text)
    return "".join(output)
