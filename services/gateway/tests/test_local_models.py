"""本機模型清單（local-model-picker D1–D4）：只列本機可對話模型，且清單不是放行依據（M-210、M-211）。"""

import asyncio
import json
from pathlib import Path

import httpx
import pytest
import yaml
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from history_helpers import MemoryBackend
from jsonschema import Draft202012Validator
from pydantic import SecretStr

from hybrid_gateway import egress, local_models
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.providers import ProviderAnswer
from hybrid_gateway.vault import Vault

ORIGIN = {"Origin": "http://127.0.0.1:8000"}
LOCAL = {
    "details": {"format": "gguf", "parameter_size": "4.0B"},
    "model_info": {"a": 1},
    "capabilities": ["completion"],
}
FORBIDDEN = {"/api/chat", "/api/generate", "/api/pull", "/api/ps"}
REMOTE_ID = "gpt-oss:120b-cloud"


def contract_validator():
    contract = yaml.safe_load(
        (Path(__file__).resolve().parents[3] / "contracts/openapi.yaml").read_text(encoding="utf-8")
    )
    schema = {"$ref": "#/components/schemas/LocalModels"}
    return Draft202012Validator(schema | {"components": contract["components"]})


class Ollama:
    """假本機 Ollama：記錄每個路徑，依模型名回 /api/show。"""

    def __init__(self, tags, shows=None, status=None):
        self.tags, self.shows, self.calls, self.chats = tags, shows or {}, [], []
        self.status = {"cloud": {"disabled": True}} if status is None else status
        self.slow = 0.0

    async def __call__(self, request):
        path = request.url.path
        self.calls.append(path)
        if path == "/api/status":
            return (
                self.status
                if isinstance(self.status, httpx.Response)
                else httpx.Response(200, json=self.status)
            )
        if path == "/api/tags":
            return self.tags if isinstance(self.tags, httpx.Response) else httpx.Response(200, json=self.tags)
        if path == "/api/show":
            if self.slow:
                await asyncio.sleep(self.slow)
            name = json.loads(request.content)["model"]
            reply = self.shows.get(name, LOCAL)
            return reply if isinstance(reply, httpx.Response) else httpx.Response(200, json=reply)
        body = json.loads(request.content)
        self.chats.append(body)
        if "format" in body:
            verdict = (
                {"injection": False, "evidence": ""}
                if "injection" in body["format"]["properties"]
                else {"level": "SAFE", "categories": [], "reason": ""}
            )
            return httpx.Response(
                200, json={"message": {"content": json.dumps(verdict)}, "done": True, "prompt_eval_count": 10}
            )
        return httpx.Response(200, json={"message": {"content": "本地回答"}, "done": True})


def tags(*names):
    return {"models": [{"name": n, "model": n} for n in names]}


@pytest.fixture
def make(tmp_path, monkeypatch):
    sent = []

    async def cloud(provider, model, message, secret, **kwargs):
        sent.append(message)
        return ProviderAnswer(text="雲端回答", sources=[])

    monkeypatch.setattr(egress, "call_provider", cloud)
    vault = Vault(tmp_path / "vault.db", Fernet.generate_key())
    vault.put("openai", SecretStr("sk-" + "0" * 24))

    def build(ollama):
        app = create_app(
            web_dist=None,
            history=ConversationStore(MemoryBackend(), Fernet.generate_key()),
            settings=Settings(_env_file=None, data_dir=tmp_path / "data"),
            vault=vault,
            ollama_transport=httpx.MockTransport(ollama),
        )
        return TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1))

    build.sent = sent
    return build


def listing(client):
    return client.get("/v1/local-models", headers=ORIGIN)


def test_only_local_chat_models_listed(make):
    ollama = Ollama(
        tags(
            "qwen3:4b",
            "remote:latest",
            "alias:latest",
            "bge-m3:latest",
            "hf.co/x/y:Q3",
            "st:latest",
            "broken:1",
            "a:1",
        ),
        {
            "remote:latest": LOCAL | {"remote_host": "https://ollama.com"},
            "alias:latest": LOCAL | {"remote_model": "gpt-oss:120b"},
            "bge-m3:latest": LOCAL | {"capabilities": ["embedding"]},
            "st:latest": LOCAL | {"details": {"format": "safetensors"}},
            "broken:1": httpx.Response(404),
            "a:1": LOCAL | {"details": {"format": "gguf", "parameter_size": 7}},
        },
    )
    with make(ollama) as client:
        r = listing(client)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    contract_validator().validate(r.json())
    assert r.json() == {
        "models": [{"id": "a:1", "parameter_size": None}, {"id": "qwen3:4b", "parameter_size": "4.0B"}]
    }
    # 啟動預熱也會打 /api/show 與 /api/chat，呼叫計數改在不起 app 的情況下單獨量。
    direct = Ollama(ollama.tags, ollama.shows)

    async def run():
        async with httpx.AsyncClient(
            base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(direct)
        ) as c:
            return await local_models.local_models(c)

    assert [m["id"] for m in asyncio.run(run())] == ["a:1", "qwen3:4b"]
    assert direct.calls.count("/api/show") == 7  # 帶斜線者不呼叫 /api/show
    assert not FORBIDDEN & set(direct.calls)


@pytest.mark.parametrize(
    "status",
    [
        {"cloud": {"disabled": False}},
        {"cloud": {"disabled": "true"}},
        {},
        httpx.Response(503),
        httpx.Response(200, text="不是 JSON"),
    ],
)
def test_cloud_enabled_or_unknown_returns_nothing(make, status):
    ollama = Ollama(tags("qwen3:4b"), status=status)
    with make(ollama) as client:
        r = listing(client)
    assert r.status_code == 503 and r.json() == {"code": "LOCAL_MODELS_UNAVAILABLE"}
    assert "/api/tags" not in ollama.calls


@pytest.mark.parametrize(
    "bad", [httpx.Response(500), httpx.Response(200, json={"models": "x"}), httpx.Response(200, json=[])]
)
def test_tags_failure_returns_503(make, bad):
    with make(Ollama(bad)) as client:
        r = listing(client)
    assert r.status_code == 503 and r.json() == {"code": "LOCAL_MODELS_UNAVAILABLE"}


def test_long_parameter_size_is_null_and_list_capped(make):
    names = [f"m{i:03d}:1" for i in range(70)]
    ollama = Ollama(
        tags(*names), {"m000:1": LOCAL | {"details": {"format": "gguf", "parameter_size": "x" * 17}}}
    )
    with make(ollama) as client:
        body = listing(client).json()
    contract_validator().validate(body)
    assert len(body["models"]) == 64 and body["models"][0] == {"id": "m000:1", "parameter_size": None}


def test_total_timeout_returns_503(make, monkeypatch):
    monkeypatch.setattr(local_models, "TOTAL_TIMEOUT", 0.2)
    ollama = Ollama(tags("a:1", "b:1", "c:1"))
    ollama.slow = 0.15
    with make(ollama) as client:
        r = listing(client)
    assert r.status_code == 503 and r.json() == {"code": "LOCAL_MODELS_UNAVAILABLE"}


def test_cross_origin_rejected(make):
    ollama = Ollama(tags("qwen3:4b"))
    with make(ollama) as client:
        r = client.get("/v1/local-models", headers={"Origin": "http://evil.test"})
    assert r.status_code == 403
    assert "/api/tags" not in ollama.calls


def test_remote_id_outside_list_never_reaches_chat(make):
    """M-211：ollama 目標不經雲端轉接器，故以假 Ollama 收到的 /api/chat 判，不以轉接器次數判。"""
    ollama = Ollama(tags("qwen3:4b"), {REMOTE_ID: LOCAL | {"remote_host": "https://ollama.com"}})
    with make(ollama) as client:
        r = client.post(
            "/v1/chat",
            json={"message": "一段合成私密原文", "target": {"provider": "ollama", "model": REMOTE_ID}},
            headers=ORIGIN,
        )
    assert r.status_code == 200
    assert (r.json()["route"], r.json()["reason_code"]) == ("BLOCK", "LOCAL_UNAVAILABLE")
    assert [c for c in ollama.chats if c["model"] == REMOTE_ID] == []
    assert make.sent == []
