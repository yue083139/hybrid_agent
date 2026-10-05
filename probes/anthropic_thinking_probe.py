"""Claude 混合區塊合成探針；不得呼叫真雲端。"""

import asyncio
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

from hybrid_gateway import providers
from pydantic import SecretStr


def main():
    path = (
        Path(__file__).resolve().parents[1]
        / "services/gateway/tests/test_additional_cloud_provider.py"
    )
    spec = importlib.util.spec_from_file_location("synthetic_helpers", path)
    helpers = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helpers)

    def handler(request):
        if request.method == "GET":
            return helpers.response("anthropic", json=helpers.model_page("anthropic"))
        body = helpers.completion("anthropic")
        body["content"].insert(
            0, {"type": "thinking", "thinking": "合成思考標記", "signature": "0"}
        )
        return helpers.response("anthropic", json=body)

    clients = []

    def factory():
        client = helpers.httpx2.AsyncClient(
            transport=helpers.httpx2.MockTransport(handler), trust_env=False
        )
        clients.append(client)
        return client

    with patch.object(providers, "_http_client", factory):
        try:
            answer = asyncio.run(
                providers.call_provider(
                    "anthropic",
                    "synthetic-model",
                    "合成一般問題",
                    SecretStr(helpers.KEY),
                )
            )
            result = {"outcome": "success", "thinking_excluded": answer == "合成回答"}
        except RuntimeError:
            result = {"outcome": "PROVIDER_ERROR", "thinking_excluded": None}
    result["clients_closed"] = all(client.is_closed for client in clients)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
