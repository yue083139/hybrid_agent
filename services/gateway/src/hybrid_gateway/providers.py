"""只有 egress 可呼叫；固定目的地、不重試、不回傳上游錯誤。"""

import asyncio
import logging
import re

import httpx2
from openai import AsyncOpenAI
from pydantic import SecretStr

# SDK 診斷可能含請求或回應本體；本產品只保留 gateway 的請求 metadata。
_sdk_log = logging.getLogger("openai")
_sdk_log.handlers.clear()
_sdk_log.addHandler(logging.NullHandler())
_sdk_log.propagate = False
CHAT_TIMEOUT = 60
METADATA_TIMEOUT = 10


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
