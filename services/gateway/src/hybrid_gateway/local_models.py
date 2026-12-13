"""本機可用模型清單（local-model-picker D1–D4）：只讀 status／tags／show，不載入模型；清單不是放行依據。"""

import asyncio
import re

import httpx

from hybrid_gateway.ollama_client import is_local_model

MODEL_ID = re.compile(r"[A-Za-z0-9._:-]{1,128}")
LIMIT = 64
CALL_TIMEOUT = 5
TOTAL_TIMEOUT = 15


class Unavailable(Exception):
    pass


async def _json(response: httpx.Response):
    response.raise_for_status()
    return response.json()


async def _collect(client: httpx.AsyncClient) -> list[dict]:
    status = await _json(await client.get("/api/status", timeout=CALL_TIMEOUT))
    # 雲端未停用時任何本機名稱都可能被代理，整份不回。
    if not isinstance(status, dict) or not isinstance(status.get("cloud"), dict):
        raise Unavailable
    if status["cloud"].get("disabled") is not True:
        raise Unavailable
    tags = await _json(await client.get("/api/tags", timeout=CALL_TIMEOUT))
    if not isinstance(tags, dict) or not isinstance(tags.get("models"), list):
        raise Unavailable
    names = sorted(
        {
            item["name"]
            for item in tags["models"]
            if isinstance(item, dict)
            and isinstance(item.get("name"), str)
            and MODEL_ID.fullmatch(item["name"])
        }
    )
    models = []
    # 依序呼叫，避免同時對 Ollama 發大量請求。
    for name in names:
        if len(models) == LIMIT:
            break
        try:
            show = await _json(await client.post("/api/show", json={"model": name}, timeout=CALL_TIMEOUT))
        except (httpx.HTTPError, ValueError):
            continue
        if not is_local_model(show):
            continue
        capabilities = show.get("capabilities")
        if not isinstance(capabilities, list) or "completion" not in capabilities:
            continue
        size = show["details"].get("parameter_size")
        models.append(
            {"id": name, "parameter_size": size if isinstance(size, str) and len(size) <= 16 else None}
        )
    return models


async def local_models(client: httpx.AsyncClient) -> list[dict]:
    try:
        async with asyncio.timeout(TOTAL_TIMEOUT):
            return await _collect(client)
    except Unavailable:
        raise
    except Exception:
        raise Unavailable from None
