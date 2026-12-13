"""只有 egress 可呼叫；固定目的地、不重試、不回傳上游錯誤。"""

import asyncio
import logging
import re
import time
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
from enum import Enum
from typing import get_args, get_origin
from urllib.parse import urlsplit

import httpx
import httpx2
from anthropic import AsyncAnthropic
from anthropic import BadRequestError as AnthropicBadRequest
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from openai import AsyncOpenAI
from openai import BadRequestError as OpenAIBadRequest
from pydantic import BaseModel, SecretStr

from hybrid_gateway.models import CURATED_MODELS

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
MAX_SOURCES = 20
MAX_SOURCE_TITLE = 300
MAX_SOURCE_URL = 2048
# 與 contracts/openapi.yaml Source.url 同式；另擋控制字元與空主機名。
SOURCE_URL = re.compile(r"https://[^\s/?#:@]+(:[0-9]+)?([/?#][^\s]*)?")
OPENAI_SEARCH_TOOLS = [{"type": "web_search"}]
OPENAI_SOURCE_REQUEST = "\n請搜尋網頁確認答案，附上至少一個實際 https 網頁來源。"
# 20260209 起預設經程式執行沙箱過濾，會多出執行區塊；固定基本版（cloud-web-search D2）。
ANTHROPIC_SEARCH_TOOLS = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}]
OPENAI_OUTPUT_ITEMS = {"message", "web_search_call", "reasoning"}
ANTHROPIC_SEARCH_BLOCKS = {"server_tool_use", "web_search_tool_result"}


@dataclass(frozen=True)
class ProviderAnswer:
    text: str
    sources: list[dict] = field(default_factory=list)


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


async def call_provider(
    provider: str,
    model: str,
    message: str,
    api_key: SecretStr,
    *,
    web_search: bool = False,
    reasoning_effort: str | None = None,
    system: str | None = None,
) -> ProviderAnswer:
    """system 為已判定可附帶的自訂指示，走各家原生系統欄位；None 時請求參數與既有完全相同（D6）。"""
    try:
        if provider in {"gemini", "anthropic"}:
            return await _additional_chat(
                provider, model, message, api_key, web_search, reasoning_effort, system
            )
        if provider != "openai":
            raise ValueError()
        async with asyncio.timeout(CHAT_TIMEOUT), _client(api_key) as client:
            # model 不經內容分類；只接受帳號真清單中的 ID，不能讓它成為任意文字出境欄位。
            ids = _model_ids(await client.models.list(), api_key)
            if model not in ids:
                raise ValueError()

            async def send(tools):
                return await client.responses.create(
                    stream=False, **_openai_request(model, message, tools, reasoning_effort, system)
                )

            result, searched = await _with_tool_fallback(send, web_search)
        return _openai_answer(result, api_key, searched)
    except Exception:
        raise RuntimeError("PROVIDER_ERROR") from None


def _openai_request(model, message, tools, reasoning_effort, system) -> dict:
    """串流與非串流共用的請求參數（除 stream 外逐鍵相同，streaming-replies D4）。"""
    extra = (
        {
            "tools": OPENAI_SEARCH_TOOLS,
            "tool_choice": "required",
            "include": ["web_search_call.action.sources"],
        }
        if tools
        else {}
    )
    return {
        "model": model,
        "input": message + OPENAI_SOURCE_REQUEST if tools else message,
        "store": False,
        "max_output_tokens": 4096,
        **({"reasoning": {"effort": reasoning_effort}} if reasoning_effort else {}),
        **({"instructions": system} if system is not None else {}),
        **extra,
    }


def _anthropic_request(model, message, tools, reasoning_effort, system) -> dict:
    extra = {"tools": ANTHROPIC_SEARCH_TOOLS} if tools else {}
    extra.update(reasoning_parameters("anthropic", model, reasoning_effort))
    if system is not None:
        extra["system"] = system
    return {"model": model, "max_tokens": 4096, "messages": [{"role": "user", "content": message}], **extra}


async def stream_provider(
    provider: str,
    model: str,
    message: str,
    api_key: SecretStr,
    *,
    on_text,
    web_search: bool = False,
    reasoning_effort: str | None = None,
    system: str | None = None,
) -> ProviderAnswer:
    """逐段把上游文字交 on_text，結束時回驗證過的完成全文；任何失敗一律 PROVIDER_ERROR。

    Gemini 與 Anthropic 搜尋開啟時走緩衝：現行非串流呼叫驗證通過後一次交出（streaming-replies D4）。
    """
    try:
        if provider == "gemini" or (provider == "anthropic" and web_search):
            answer = await call_provider(
                provider,
                model,
                message,
                api_key,
                web_search=web_search,
                reasoning_effort=reasoning_effort,
                system=system,
            )
            await on_text(answer.text)
            return answer
        if provider == "anthropic":
            return await _anthropic_stream(model, message, api_key, reasoning_effort, system, on_text)
        if provider != "openai":
            raise ValueError()
        async with asyncio.timeout(CHAT_TIMEOUT), _client(api_key) as client:
            ids = _model_ids(await client.models.list(), api_key)
            if model not in ids:
                raise ValueError()
            emitted = False
            streamed: list[str] = []

            async def send(tools):
                nonlocal emitted
                stream = await client.responses.create(
                    stream=True, **_openai_request(model, message, tools, reasoning_effort, system)
                )
                final = None
                try:
                    async with stream:
                        async for event in stream:
                            if event.type == "response.output_text.delta":
                                emitted = True
                                streamed.append(event.delta)
                                await on_text(event.delta)
                            elif event.type == "response.completed":
                                final = event.response
                            elif event.type in {"response.failed", "response.incomplete", "error"}:
                                raise ValueError()
                except Exception:
                    # 已交出逐段後不得降級重送：包成非 400 錯誤，讓 _with_tool_fallback 原樣上拋。
                    if emitted:
                        raise ValueError() from None
                    raise
                if final is None:
                    raise ValueError()
                return final

            result, searched = await _with_tool_fallback(send, web_search)
        answer = _openai_answer(result, api_key, searched)
        # 完成物件須等於已交出的逐段串接；不等表示上游自相矛盾，不採信（D4）。
        if answer.text != "".join(streamed):
            raise ValueError()
        return answer
    except Exception:
        raise RuntimeError("PROVIDER_ERROR") from None


async def _anthropic_stream(model, message, api_key, reasoning_effort, system, on_text) -> ProviderAnswer:
    async with asyncio.timeout(CHAT_TIMEOUT), _additional_client("anthropic", api_key) as client:
        if model not in await _additional_model_ids(client, "anthropic", api_key):
            raise ValueError()
        request = _anthropic_request(model, message, False, reasoning_effort, system)
        streamed = []
        async with client.messages.stream(**request) as stream:
            async for text in stream.text_stream:
                streamed.append(text)
                await on_text(text)
            result = await stream.get_final_message()
    text, _ = _anthropic_text(result, False)
    if (
        not isinstance(text, str)
        or not text.strip()
        or api_key.get_secret_value() in text
        or text != "".join(streamed)
    ):
        raise ValueError()
    return ProviderAnswer(text, [])


def _openai_answer(result, api_key: SecretStr, searched: bool) -> ProviderAnswer:
    """非串流與串流（response.completed 的完成物件）共用的全文驗證（streaming-replies D4）。"""
    text = result.output_text
    if (
        result.status != "completed"
        or not isinstance(text, str)
        or not text.strip()
        or api_key.get_secret_value() in text
        or any(item.type not in OPENAI_OUTPUT_ITEMS for item in result.output)
        or (not searched and any(item.type == "web_search_call" for item in result.output))
    ):
        raise ValueError()
    pairs = [
        (note.url, note.title)
        for item in result.output
        if item.type == "message"
        for part in item.content
        if part.type == "output_text"
        for note in (part.annotations or [])
        if note.type == "url_citation"
    ]
    # 時間等資料源未必有網址；只補供應商實際檢索 URL，引用標題優先。
    if searched:
        pairs.extend(
            (source.url, None)
            for item in result.output
            if item.type == "web_search_call"
            for source in (getattr(item.action, "sources", None) or [])
            if source.type == "url"
        )
    return ProviderAnswer(text, _sources(pairs, api_key) if searched else [])


async def probe_provider_capabilities(provider: str, model: str, api_key: SecretStr) -> dict:
    """送合成搜尋題驗證 medium；只回傳安全 metadata，不回傳回答或上游錯誤。"""
    started = time.perf_counter()
    result = {
        "provider": provider,
        "model": model,
        "medium": "failed",
        "search": "failed",
        "latency_ms": None,
        "usage": {},
        "source_count": 0,
    }
    try:
        if provider == "openai":
            async with asyncio.timeout(CHAT_TIMEOUT), _client(api_key) as client:
                response = await client.responses.create(
                    model=model,
                    input="請搜尋今天的 UTC 日期，並引用一個官方時間來源。",
                    reasoning={"effort": "medium"},
                    tools=OPENAI_SEARCH_TOOLS,
                    tool_choice="required",
                    include=["web_search_call.action.sources"],
                    store=False,
                    stream=False,
                    max_output_tokens=4096,
                )
            source_count = sum(
                len(getattr(item.action, "sources", None) or [])
                for item in response.output
                if item.type == "web_search_call"
            )
            usage = response.usage
            result["usage"] = {
                "input_tokens": getattr(usage, "input_tokens", None),
                "output_tokens": getattr(usage, "output_tokens", None),
                "total_tokens": getattr(usage, "total_tokens", None),
            }
            text_ok = response.status == "completed" and bool(response.output_text.strip())
        elif provider == "gemini":
            async with asyncio.timeout(CHAT_TIMEOUT), _additional_client(provider, api_key) as client:
                response = await client.models.generate_content(
                    model=model,
                    contents="請搜尋今天的 UTC 日期，並引用一個官方時間來源。",
                    config=types.GenerateContentConfig(
                        max_output_tokens=4096,
                        thinking_config=types.ThinkingConfig(thinking_level="medium"),
                        tools=[types.Tool(google_search=types.GoogleSearch())],
                        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                    ),
                )
            text_ok = bool(_gemini_text(response).strip())
            grounding = response.candidates[0].grounding_metadata
            source_count = len((grounding.grounding_chunks if grounding else None) or [])
            usage = response.usage_metadata
            result["usage"] = {
                "input_tokens": getattr(usage, "prompt_token_count", None),
                "output_tokens": getattr(usage, "candidates_token_count", None),
                "thinking_tokens": getattr(usage, "thoughts_token_count", None),
                "total_tokens": getattr(usage, "total_token_count", None),
            }
        elif provider == "anthropic":
            async with asyncio.timeout(CHAT_TIMEOUT), _additional_client(provider, api_key) as client:
                response = await client.messages.create(
                    model=model,
                    max_tokens=4096,
                    stream=False,
                    messages=[{"role": "user", "content": "請搜尋今天的 UTC 日期，並引用一個官方時間來源。"}],
                    output_config={"effort": "medium"},
                    tools=ANTHROPIC_SEARCH_TOOLS,
                )
            text, pairs = _anthropic_text(response, searched=True)
            text_ok = bool(text.strip())
            source_count = len(pairs)
            result["usage"] = {
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
            }
        else:
            raise ValueError()
        result["medium"] = "passed" if text_ok else "failed"
        result["search"] = "passed" if source_count else "failed"
        result["source_count"] = source_count
    except Exception as error:
        result["failure"] = {
            "exception_type": type(error).__name__,
            "status": getattr(error, "status_code", getattr(error, "code", None)),
        }
    result["latency_ms"] = round((time.perf_counter() - started) * 1000)
    return result


async def _with_tool_fallback(send, web_search):
    """帶搜尋工具的生成請求遇 400 時，不帶工具重送恰一次（cloud-web-search D5）；其餘錯誤原樣上拋。"""
    if not web_search:
        return await send(False), False
    try:
        return await send(True), True
    except Exception as error:
        if not _is_bad_request(error):
            raise
    return await send(False), False


def _is_bad_request(error):
    if isinstance(error, (OpenAIBadRequest, AnthropicBadRequest)):
        return True
    return isinstance(error, genai_errors.ClientError) and error.code == 400


def _sources(pairs, api_key):
    """三家共用的來源驗證：不合格者捨棄，含金鑰者整則失敗（cloud-web-search D4）。"""
    key = api_key.get_secret_value()
    output, seen = [], set()
    for url, title in pairs:
        if (isinstance(url, str) and key in url) or (isinstance(title, str) and key in title):
            raise ValueError()
        if (
            not isinstance(url, str)
            or len(url) > MAX_SOURCE_URL
            or not SOURCE_URL.fullmatch(url)
            or any(not char.isprintable() for char in url)
            or url in seen
        ):
            continue
        try:
            # 正則放行的方括號主機或 NFKC 後成分隔符的字元會讓 urlsplit 拋錯；捨棄該筆而非整則失敗。
            host = urlsplit(url).hostname
        except ValueError:
            continue
        if not host:
            continue
        clean = "".join(char for char in title if char.isprintable()) if isinstance(title, str) else ""
        # 刪去零寬等不可列印字元後可能拼回金鑰，清理後再比一次。
        if key in clean:
            raise ValueError()
        clean = clean.strip()[:MAX_SOURCE_TITLE].strip() or host
        seen.add(url)
        output.append({"url": url, "title": clean})
        if len(output) == MAX_SOURCES:
            break
    return output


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
                        not isinstance(action, str) for action in item.get("supportedGenerationMethods", [])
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


def reasoning_parameters(provider: str, model: str, effort: str | None) -> dict:
    if effort is None:
        return {}
    if CURATED_MODELS.get(provider, {}).get(model) != effort:
        raise ValueError()
    if provider == "gemini":
        return {"thinking_level": effort}
    if provider == "anthropic":
        return {"output_config": {"effort": effort}}
    if provider == "openai":
        return {"reasoning": {"effort": effort}}
    raise ValueError()


async def _additional_chat(provider, model, message, api_key, web_search, reasoning_effort=None, system=None):
    async with asyncio.timeout(CHAT_TIMEOUT), _additional_client(provider, api_key) as client:
        if model not in await _additional_model_ids(client, provider, api_key):
            raise ValueError()
        if provider == "gemini":

            async def send(tools):
                extra = {"tools": [types.Tool(google_search=types.GoogleSearch())]} if tools else {}
                return await client.models.generate_content(
                    model=model,
                    contents=message,
                    config=types.GenerateContentConfig(
                        max_output_tokens=4096,
                        **(
                            {
                                "thinking_config": types.ThinkingConfig(
                                    **reasoning_parameters(provider, model, reasoning_effort)
                                )
                            }
                            if reasoning_effort
                            else {}
                        ),
                        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                        **({"system_instruction": system} if system is not None else {}),
                        **extra,
                    ),
                )

            result, searched = await _with_tool_fallback(send, web_search)
            text = _gemini_text(result)
            grounding = result.candidates[0].grounding_metadata
            pairs = [
                (chunk.web.uri, chunk.web.title)
                for chunk in ((grounding.grounding_chunks if grounding else None) or [])
                if chunk.web is not None
            ]
        else:

            async def send(tools):
                return await client.messages.create(
                    stream=False, **_anthropic_request(model, message, tools, reasoning_effort, system)
                )

            result, searched = await _with_tool_fallback(send, web_search)
            text, pairs = _anthropic_text(result, searched)
        if not isinstance(text, str) or not text.strip() or api_key.get_secret_value() in text:
            raise ValueError()
        return ProviderAnswer(text, _sources(pairs, api_key) if searched else [])


def _anthropic_text(result, searched=False):
    if result.stop_reason != "end_turn" or not result.content:
        raise ValueError()
    # 搜尋前的文字是過場句；答案與引用只取最後一個搜尋區塊之後（cloud-web-search D3）。
    last_search = max(
        (index for index, part in enumerate(result.content) if part.type in ANTHROPIC_SEARCH_BLOCKS),
        default=-1,
    )
    output, pairs = [], []
    for index, part in enumerate(result.content):
        if part.type == "text":
            if not isinstance(getattr(part, "text", None), str):
                raise ValueError()
            if index > last_search:
                output.append(part.text)
                for citation in getattr(part, "citations", None) or []:
                    if citation.type == "web_search_result_location":
                        pairs.append((citation.url, citation.title))
        elif part.type == "server_tool_use" and searched:
            if part.name != "web_search":
                raise ValueError()
        elif part.type == "web_search_tool_result" and searched:
            if not isinstance(part.content, list) and not isinstance(
                getattr(part.content, "error_code", None), str
            ):
                raise ValueError()
        elif part.type == "thinking":
            # 新模型預設可能含思考區塊；只驗型別，不將內容或簽章進入答案。
            if not all(isinstance(getattr(part, field, None), str) for field in ("thinking", "signature")):
                raise ValueError()
        elif part.type == "redacted_thinking":
            if not isinstance(getattr(part, "data", None), str):
                raise ValueError()
        else:
            raise ValueError()
    return "".join(output), pairs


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
