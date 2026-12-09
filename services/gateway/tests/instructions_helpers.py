"""自訂指示測試共用的假 Ollama 與應用組裝；只用合成文字，雲端一律以假轉接器替換。"""

import json

import httpx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from history_helpers import MemoryBackend
from pydantic import SecretStr

from hybrid_gateway import egress
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.providers import ProviderAnswer
from hybrid_gateway.vault import Vault

ORIGIN = {"Origin": "http://127.0.0.1:8000"}
CLOUD = {"provider": "openai", "model": "m"}
LOCAL = {"provider": "ollama", "model": "qwen3:4b"}
KEY = "sk-" + "0" * 24
NO_SYSTEM = "〈沒有收到系統訊息〉"
WARMUP = chr(10) + "你好" + chr(10)


class FakeOllama:
    """分類請求依文字決定結果；本機回答原樣回聲收到的 system 內容（評審建議，使 D7 退回時會紅）。"""

    def __init__(self):
        self.calls = []
        self.fail_on: set[str] = set()
        self.garbage_on: set[str] = set()
        self.flag_on: set[str] = set()
        self.down = False
        self.local_down = False

    def classification_texts(self):
        # 啟動暖機固定以「你好」打一次分類，與指示、訊息無關，排除在外。
        texts = ["".join(m["content"] for m in body["messages"]) for body in self.calls if "format" in body]
        return [t for t in texts if WARMUP not in t]

    def local_bodies(self):
        return [body for body in self.calls if "format" not in body]

    def handler(self, request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(
                200, json={"details": {"format": "gguf"}, "model_info": {"general.architecture": "qwen3"}}
            )
        body = json.loads(request.content)
        self.calls.append(body)
        if "format" not in body:
            if self.local_down:
                raise httpx.ConnectError("合成")
            system = [m["content"] for m in body["messages"] if m["role"] == "system"]
            reply = "本地回聲：" + (system[0] if system else NO_SYSTEM)
            return httpx.Response(200, json={"message": {"content": reply}, "done": True})
        text = "".join(m["content"] for m in body["messages"])
        if self.down or any(word in text for word in self.fail_on):
            raise httpx.ReadTimeout("合成")
        if any(word in text for word in self.garbage_on):
            return httpx.Response(
                200, json={"message": {"content": "不是 JSON"}, "done": True, "prompt_eval_count": 10}
            )
        if "injection" in body["format"]["properties"]:
            content = {"injection": False, "evidence": ""}
        elif any(word in text for word in self.flag_on):
            content = {"level": "HIGH_RISK", "categories": ["COMPANY_CONFIDENTIAL"], "reason": ""}
        else:
            content = {"level": "SAFE", "categories": [], "reason": ""}
        return httpx.Response(
            200,
            json={"message": {"content": json.dumps(content)}, "done": True, "prompt_eval_count": 10},
        )


class FakeCloud:
    """記錄每次雲端呼叫的全部參數；回答可設定成含占位符，用來驗證還原。"""

    def __init__(self):
        self.calls = []
        self.reply = "雲端回答"
        self.reply_with = None

    async def __call__(self, provider, model, message, secret, **kwargs):
        self.calls.append(
            {"provider": provider, "model": model, "message": message, "system": None, **kwargs}
        )
        call = self.calls[-1]
        return ProviderAnswer(text=self.reply_with(call) if self.reply_with else self.reply, sources=[])

    def serialized(self):
        return json.dumps(self.calls, ensure_ascii=False, default=str)


def build(tmp_path, monkeypatch, *, cloud=None, fake=None, vault=True, history=True):
    fake = fake or FakeOllama()
    cloud = cloud or FakeCloud()
    monkeypatch.setattr(egress, "call_provider", cloud)
    store = None
    if vault:
        store = Vault(tmp_path / "vault.db", Fernet.generate_key())
        store.put("openai", SecretStr(KEY))
    app = create_app(
        web_dist=None,
        history=ConversationStore(MemoryBackend(), Fernet.generate_key()) if history else None,
        settings=Settings(_env_file=None, data_dir=tmp_path),
        vault=store,
        ollama_transport=httpx.MockTransport(fake.handler),
    )
    client = TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1))
    return client, fake, cloud, store


def put_instructions(client, text, enabled=True):
    response = client.put("/v1/custom-instructions", json={"text": text, "enabled": enabled}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    return response.json()
