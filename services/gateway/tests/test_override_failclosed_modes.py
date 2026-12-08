"""預設不出境在兩種覆寫 mode 下維持（override-three-choices D9）。

判定器一律故障（分類器逾時）；每條出境路徑 × 每種 mode × 每種無效覆寫，假轉接器呼叫次數都必須為 0。
"""

import json
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from history_helpers import MemoryBackend
from pydantic import SecretStr
from test_block_review import KEY, ORIGIN, digest

from hybrid_gateway import egress, exposure, risk
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.providers import ProviderAnswer
from hybrid_gateway.vault import Vault

CLOUD = {"provider": "openai", "model": "m"}


def down_handler(request):
    if request.url.path == "/api/status":
        return httpx.Response(200, json={"cloud": {"disabled": True}})
    if request.url.path == "/api/show":
        return httpx.Response(
            200, json={"details": {"format": "gguf"}, "model_info": {"general.architecture": "qwen3"}}
        )
    body = json.loads(request.content)
    if "format" not in body:
        return httpx.Response(200, json={"message": {"content": "本地回答"}, "done": True})
    raise httpx.ReadTimeout("合成")


@pytest.fixture
def stack(tmp_path, monkeypatch):
    sent = []

    async def cloud(provider, model, message, secret, **kwargs):
        sent.append(message)
        return ProviderAnswer(text="雲端回答", sources=[])

    monkeypatch.setattr(egress, "call_provider", cloud)
    vault = Vault(tmp_path / "vault.db", Fernet.generate_key())
    vault.put("openai", SecretStr("sk-" + "0" * 24))
    app = create_app(
        web_dist=None,
        history=ConversationStore(MemoryBackend(), Fernet.generate_key()),
        settings=Settings(_env_file=None, data_dir=tmp_path),
        vault=vault,
        ollama_transport=httpx.MockTransport(down_handler),
    )
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1)) as client:
        yield client, sent


def send(client, path, message, override=None):
    """path 為 chat 或 conversation；回傳 (首判結果, 回應)。"""
    if path == "chat":

        def post(body):
            return client.post("/v1/chat", json={"message": message, "target": CLOUD, **body}, headers=ORIGIN)

        first = post({}).json()
        return first, (lambda value: post({"override": value}))
    cid = client.post("/v1/conversations", json={"target": CLOUD}, headers=ORIGIN).json()["id"]

    def post(body):
        revision = client.get(f"/v1/conversations/{cid}", headers=ORIGIN).json()["revision"]
        payload = {
            "request_id": str(uuid4()),
            "expected_revision": revision,
            "message": message,
            "target": CLOUD,
            **body,
        }
        return client.post(f"/v1/conversations/{cid}/chat", json=payload, headers=ORIGIN)

    first = post({}).json()["turn"]["result"]
    return first, (lambda value: post({"override": value}))


def valid(message, first, mode, phrase=None):
    value = {
        "mode": mode,
        "content_sha256": digest(message),
        "acknowledged_reason": first["reason_code"],
        "acknowledged_categories": first["categories"],
    }
    if phrase is not None:
        value["credential_phrase"] = phrase
    return value


@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_failclosed_no_override(stack, path):
    client, sent = stack
    first, _ = send(client, path, "一段規則抓不到的合成敘述")
    assert first["level"] == "HIGH_RISK" and first["reason_code"] == "CLASSIFIER_UNAVAILABLE"
    assert sent == []


def broken(case, message, first, mode):
    value = valid(message, first, mode)
    if case == "hash":
        value["content_sha256"] = digest("另一則訊息")
    elif case == "reason":
        value["acknowledged_reason"] = "MODEL_FLAGGED"
    elif case == "category":
        value["acknowledged_categories"] = []
    elif case == "missing-mode":
        del value["mode"]
    return value


CASES = ["hash", "reason", "category", "phrase", "missing-mode", "exposure-none", "recompute-raises"]


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("mode", ["RAW", "MASK_ALL"])
@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_failclosed_matrix(stack, monkeypatch, path, mode, case):
    client, sent = stack
    message = "請回覆 synthetic@example.test"
    if case == "phrase":
        message = "設定 " + KEY
    if case == "exposure-none":

        def boom(*args, **kwargs):
            raise RuntimeError("合成前處理故障")

        monkeypatch.setattr(risk, "prepare_exposure", boom)
        monkeypatch.setattr("hybrid_gateway.conversation_context.prepare_exposure", boom)
    first, override = send(client, path, message)
    assert first["level"] == "HIGH_RISK"
    if case == "recompute-raises":

        def boom(self, *args, **kwargs):
            raise RuntimeError("合成重算故障")

        monkeypatch.setattr(exposure.Exposure, "override_spans", boom)
    if case == "category":
        assert first["categories"], "此案需有類別才能構成類別不符"
    response = override(broken(case, message, first, mode))
    assert sent == [], (case, response.status_code)
