"""核對官方 SDK 線路形狀；成功解析用合成回應，真連線只送全零假金鑰。"""

import argparse
import asyncio
import json
from importlib.metadata import version
from pathlib import Path

import httpx2
from openai import APIStatusError, AsyncOpenAI


async def probe(live_auth):
    wires = []

    def handler(request):
        payload = json.loads(request.content) if request.content else None
        wires.append({"method": request.method, "path": request.url.path, "body_keys": sorted(payload or {})})
        if request.url.path == "/v1/models":
            return httpx2.Response(200, json={"object": "list", "data": [{"id": "synthetic-model", "object": "model", "created": 0, "owned_by": "synthetic"}]})
        assert payload["store"] is False and payload["stream"] is False
        assert payload["input"] == "合成一般問題"
        return httpx2.Response(200, json={"id": "resp_0", "object": "response", "created_at": 0, "status": "completed", "model": "synthetic-model", "output": [{"id": "msg_0", "type": "message", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": "合成回答", "annotations": []}]}]})

    async with AsyncOpenAI(api_key="sk-" + "0" * 32, base_url="https://api.openai.com/v1", max_retries=0, http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler), trust_env=False, follow_redirects=False, timeout=10)) as client:
        models = await client.models.list()
        response = await client.responses.create(model="synthetic-model", input="合成一般問題", store=False, stream=False, max_output_tokens=4096)
    result = {"openai": version("openai"), "httpx2": version("httpx2"), "models_parsed": len(models.data), "output_text_parsed": response.output_text == "合成回答", "wires": wires, "success_source": "synthetic_transport", "live_answer": "未跑：需要使用者經網頁填入真金鑰"}
    if live_auth:
        async with AsyncOpenAI(api_key="sk-" + "0" * 32, base_url="https://api.openai.com/v1", max_retries=0, http_client=httpx2.AsyncClient(trust_env=False, follow_redirects=False, timeout=10)) as client:
            try:
                await client.models.list()
                result["live_auth"] = "非預期成功"
            except APIStatusError as exc:
                result["live_auth"] = {"status": exc.status_code, "exception_type": type(exc).__name__}
            except Exception as exc:
                result["live_auth"] = {"exception_type": type(exc).__name__, "status": "連線未完成"}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-auth", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = asyncio.run(probe(args.live_auth))
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
