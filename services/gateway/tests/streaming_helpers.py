"""streaming-replies 驗收共用：合成判定器、雲端串流替身、本地 NDJSON、SSE 解析。

全部合成資料；假金鑰為 sk- 後接全 0。雲端轉接器一律以計數替身取代，不連任何外部主機。
"""

import asyncio
import json
from pathlib import Path
from uuid import uuid4

import httpx
import yaml
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from history_helpers import MemoryBackend
from jsonschema import Draft202012Validator
from pydantic import SecretStr

from hybrid_gateway import egress
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.providers import ProviderAnswer
from hybrid_gateway.vault import Vault

SECRET = "sk-" + "0" * 24
FLAG = "一段規則抓不到的合成高危敘述"
EMAIL = "synthetic.user@example.com"
SENSITIVE = f"請回信給 {EMAIL} 確認"
SAFE = "合成一般問題"
CLOUD = {"provider": "openai", "model": "m"}
LOCAL = {"provider": "ollama", "model": "qwen3:4b"}
ORIGIN = {"Origin": "http://127.0.0.1:8000"}
CONTRACT = yaml.safe_load(
    (Path(__file__).resolve().parents[3] / "contracts/openapi.yaml").read_text(encoding="utf-8")
)


def contract(name, value):
    Draft202012Validator(
        {"$ref": f"#/components/schemas/{name}", "components": CONTRACT["components"]}
    ).validate(value)


def ollama_handler(state):
    """判定一律依訊息內容；本地回答依 stream 旗標回 NDJSON 或整段 JSON。"""

    async def respond(request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(
                200, json={"details": {"format": "gguf"}, "model_info": {"general.architecture": "qwen3"}}
            )
        body = json.loads(request.content)
        content = "".join(m["content"] for m in body["messages"])
        if "format" not in body:
            state.setdefault("local_requests", []).append(body)
            if state.get("local_down"):
                return httpx.Response(503)
            chunks = state.get("local_chunks", ["本地", "回答"])
            if not body.get("stream"):
                return httpx.Response(200, json={"message": {"content": "".join(chunks)}, "done": True})
            return httpx.Response(200, content=ndjson(state, chunks))
        if state.get("classifier_fault") == "timeout":
            raise httpx.ReadTimeout("合成")
        if state.get("classifier_fault") == "exception":
            raise RuntimeError("合成原文，不准記錄")
        if state.get("classifier_fault") == "json":
            return httpx.Response(
                200, json={"message": {"content": "{"}, "done": True, "prompt_eval_count": 10}
            )
        if "injection" in body["format"]["properties"]:
            verdict = {"injection": False, "evidence": ""}
        elif FLAG in content:
            verdict = {"level": "HIGH_RISK", "categories": ["COMPANY_CONFIDENTIAL"], "reason": ""}
        else:
            verdict = {"level": "SAFE", "categories": [], "reason": ""}
        return httpx.Response(
            200, json={"message": {"content": json.dumps(verdict)}, "done": True, "prompt_eval_count": 10}
        )

    return respond


async def ndjson(state, chunks):
    """逐行送出；state['local_fail_after'] 段後中斷；state['local_delay'] 秒間隔；取消時記錄。"""
    try:
        for index, chunk in enumerate(chunks):
            if state.get("local_fail_after") == index:
                raise httpx.ReadError("合成中斷")
            if state.get("local_delay"):
                await asyncio.sleep(state["local_delay"])
            state["local_sent"] = index + 1
            line = {"message": {"role": "assistant", "content": chunk}, "done": False}
            yield (json.dumps(line, ensure_ascii=False) + "\n").encode()
        final = {"message": {"role": "assistant", "content": ""}, "done": True}
        final.update(state.get("local_counts", {"prompt_eval_count": 10, "eval_count": 5}))
        yield (json.dumps(final) + "\n").encode()
    except asyncio.CancelledError:
        state["local_cancelled"] = True
        raise
    finally:
        state["local_closed"] = True


class StreamStack:
    """一個 gateway＋替身。cloud_chunks 為雲端逐段原文；cloud_final 為完成物件全文（預設＝串接）。"""

    def __init__(self, tmp_path, monkeypatch, **settings):
        self.state: dict = {}
        self.sent: list = []
        self.cloud_calls: list = []
        self.cloud_chunks = ["雲端", "回答"]
        self.cloud_final = None
        self.cloud_delay = 0.0
        self.cloud_error = None
        self.cloud_progress = 0
        self.cloud_cancelled = False

        async def call(provider, model, message, secret, **kwargs):
            self.sent.append(message)
            self.cloud_calls.append(("json", provider, model, message, kwargs))
            return ProviderAnswer(text="".join(self.cloud_chunks), sources=[])

        async def stream(provider, model, message, secret, *, on_text, **kwargs):
            self.sent.append(message)
            self.cloud_calls.append(("stream", provider, model, message, kwargs))
            try:
                for chunk in self.cloud_chunks:
                    if self.cloud_delay:
                        await asyncio.sleep(self.cloud_delay)
                    self.cloud_progress += 1
                    await on_text(chunk)
            except asyncio.CancelledError:
                self.cloud_cancelled = True
                raise
            if self.cloud_error:
                raise RuntimeError("PROVIDER_ERROR")
            text = "".join(self.cloud_chunks) if self.cloud_final is None else self.cloud_final
            return ProviderAnswer(text=text, sources=[])

        monkeypatch.setattr(egress, "call_provider", call)
        monkeypatch.setattr(egress, "stream_provider", stream, raising=False)
        self.vault = Vault(tmp_path / "vault.db", Fernet.generate_key())
        for provider in ("openai", "gemini", "anthropic"):
            self.vault.put(provider, SecretStr(SECRET))
        self.store = ConversationStore(MemoryBackend(), Fernet.generate_key())
        self.settings = {"data_dir": tmp_path / "data", **settings}

    def app(self):
        return create_app(
            web_dist=None,
            history=self.store,
            settings=Settings(_env_file=None, **self.settings),
            vault=self.vault,
            ollama_transport=httpx.MockTransport(ollama_handler(self.state)),
        )

    def client(self, app=None):
        return TestClient(app or self.app(), base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1))


def parse_events(raw: str) -> list[tuple[str, dict]]:
    """嚴格解析：每個事件恰為 event 與單行 data 兩行加空行；其他形狀即斷言失敗。"""
    assert raw.endswith("\n\n"), repr(raw[-20:])
    events = []
    for block in raw[:-2].split("\n\n"):
        lines = block.split("\n")
        assert len(lines) == 2, block
        assert lines[0].startswith("event: ") and lines[1].startswith("data: "), block
        events.append((lines[0][7:], json.loads(lines[1][6:])))
    return events


def chat_stream(client, message=SAFE, target=CLOUD, **extra):
    return client.post(
        "/v1/chat/stream", json={"message": message, "target": target, **extra}, headers=ORIGIN
    )


def chat_json(client, message=SAFE, target=CLOUD, **extra):
    return client.post("/v1/chat", json={"message": message, "target": target, **extra}, headers=ORIGIN)


def new_conversation(client, target=CLOUD):
    r = client.post("/v1/conversations", json={"target": target}, headers=ORIGIN)
    assert r.status_code in (200, 201), r.status_code
    cid = r.json()["id"]
    return cid, client.get(f"/v1/conversations/{cid}", headers=ORIGIN).json()["revision"]


def conversation_body(revision, message=SAFE, target=CLOUD, request_id=None, **extra):
    return {
        "request_id": request_id or str(uuid4()),
        "expected_revision": revision,
        "message": message,
        "target": target,
        **extra,
    }


def conversation_stream(client, cid, body):
    return client.post(f"/v1/conversations/{cid}/chat/stream", json=body, headers=ORIGIN)


def conversation_json(client, cid, body):
    return client.post(f"/v1/conversations/{cid}/chat", json=body, headers=ORIGIN)


def last_turn(client, cid):
    return client.get(f"/v1/conversations/{cid}", headers=ORIGIN).json()["turns"][-1]


def deltas(events) -> str:
    return "".join(data["text"] for name, data in events if name == "delta")
