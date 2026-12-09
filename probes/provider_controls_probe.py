"""provider-controls 提案前探針：記錄現況（搜尋是否預設開、有無停用供應商機制），不是驗收。

執行：cd services/gateway && uv run python ../../probes/provider_controls_probe.py
全程假轉接器與假金鑰（sk- 後接全 0），不連任何雲端。
"""

import asyncio
import inspect

from fastapi.testclient import TestClient
from pydantic import SecretStr

from hybrid_gateway import egress, providers
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.models import ClassifyResponse, Target
from hybrid_gateway.risk import Decision

KEY = SecretStr("sk-" + "0" * 40)
calls = []


async def fake_call(provider, model, message, api_key, *, web_search=False, reasoning_effort=None):
    calls.append(("call_provider", provider, web_search))
    return providers.ProviderAnswer("合成回答", [])


async def fake_list(provider, api_key):
    calls.append(("list_provider_models", provider, None))
    return ["synthetic-model"]


egress.call_provider = fake_call
egress.list_provider_models = fake_list
egress.get_secret = lambda provider, vault=None: KEY


def decision(level):
    result = ClassifyResponse(
        level=level, categories=[], spans=[], reason_code="CLEAN", route="CLOUD"
    )
    return Decision(result=result, masked="合成一般問題", mapping={})


print("[探針] (a) call_provider 預設參數：", inspect.signature(providers.call_provider).parameters["web_search"])
for provider in ("openai", "gemini", "anthropic"):
    calls.clear()
    asyncio.run(
        egress.dispatch(decision("SAFE"), "合成一般問題", Target(provider=provider, model="m"), None)
    )
    print(f"[探針] (b) dispatch SAFE target={provider}: 轉接器呼叫={calls}")

params = list(inspect.signature(egress.dispatch).parameters)
print("[探針] (c) dispatch 參數：", params)
print("[探針] (c) provider_metadata 參數：", list(inspect.signature(egress.provider_metadata).parameters))

app = create_app(web_dist=None, settings=Settings(_env_file=None))
client = TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1234))
print("[探針] (d) GET /v1/settings 鍵：", sorted(client.get("/v1/settings").json()))
print("[探針] (d) GET /v1/provider-controls 狀態碼：", client.get("/v1/provider-controls").status_code)
calls.clear()
for provider in ("openai", "gemini", "anthropic"):
    status = client.get(f"/v1/providers/{provider}/models").status_code
    print(f"[探針] (e) GET /v1/providers/{provider}/models 狀態碼={status}")
print("[探針] (e) 模型清單轉接器呼叫：", calls)
