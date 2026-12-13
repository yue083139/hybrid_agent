"""settings-risk-action 驗收：高危處置的取值優先序、持久化、fail-closed、寫入端點與稽核。

全部合成資料；假金鑰為 sk- 後接全 0。雲端轉接器一律以計數替身取代。
"""

import json
import logging
import re
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from history_helpers import MemoryBackend
from pydantic import SecretStr

from hybrid_gateway import app as app_module
from hybrid_gateway import egress
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.master_key import VaultUnavailable
from hybrid_gateway.providers import ProviderAnswer
from hybrid_gateway.vault import Vault

FLAG = "一段規則抓不到的合成敘述"
LOCAL = {"provider": "ollama", "model": "qwen3:4b"}
CLOUD = {"provider": "openai", "model": "m"}
ORIGIN = {"Origin": "http://127.0.0.1:8000"}
JSON = {**ORIGIN, "Content-Type": "application/json"}
SETTING = "high-risk-action.json"
LINE = re.compile(r"^setting=high_risk_action( [a-z_]+=([A-Z_]+|failed))+$")


def handler(state):
    def respond(request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(
                200, json={"details": {"format": "gguf"}, "model_info": {"general.architecture": "qwen3"}}
            )
        body = json.loads(request.content)
        content = "".join(m["content"] for m in body["messages"])
        if "format" not in body:
            if state.get("down"):
                return httpx.Response(503)
            return httpx.Response(200, json={"message": {"content": "本地回答"}, "done": True})
        if state.get("down") or state.get("classifier_down"):
            raise httpx.ReadTimeout("合成")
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


class Stack:
    def __init__(self, tmp_path, monkeypatch, **settings):
        self.sent, self.state = [], {}
        self.data_dir = settings.pop("data_dir", tmp_path / "data")

        async def cloud(provider, model, message, secret, **kwargs):
            self.sent.append(message)
            return ProviderAnswer(text="雲端回答", sources=[])

        monkeypatch.setattr(egress, "call_provider", cloud)
        self.vault = Vault(tmp_path / "vault.db", Fernet.generate_key())
        self.vault.put("openai", SecretStr("sk-" + "0" * 24))
        self.store = ConversationStore(MemoryBackend(), Fernet.generate_key())
        self.settings = settings

    @property
    def folder(self):
        return self.data_dir / "settings"

    def app(self):
        return create_app(
            web_dist=None,
            history=self.store,
            settings=Settings(_env_file=None, data_dir=self.data_dir, **self.settings),
            vault=self.vault,
            ollama_transport=httpx.MockTransport(handler(self.state)),
        )

    def client(self, app=None, address=("127.0.0.1", 1)):
        return TestClient(app or self.app(), base_url="http://127.0.0.1:8000", client=address)

    def write(self, raw: bytes):
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / SETTING).write_bytes(raw)


@pytest.fixture
def stack(tmp_path, monkeypatch):
    return Stack(tmp_path, monkeypatch)


def saved(value):
    return json.dumps({"version": 1, "value": value}).encode()


def current(client):
    body = client.get("/v1/settings", headers=ORIGIN).json()
    return body["high_risk_action"], body["high_risk_action_source"]


def chat_route(client, target=CLOUD):
    r = client.post("/v1/chat", json={"message": FLAG, "target": target}, headers=ORIGIN)
    assert r.status_code == 200, r.status_code
    return r.json()["route"], r.json()["answer"]


def conversation_route(client, target=CLOUD):
    cid = client.post("/v1/conversations", json={"target": CLOUD}, headers=ORIGIN).json()["id"]
    revision = client.get(f"/v1/conversations/{cid}", headers=ORIGIN).json()["revision"]
    body = {"request_id": str(uuid4()), "expected_revision": revision, "message": FLAG, "target": target}
    r = client.post(f"/v1/conversations/{cid}/chat", json=body, headers=ORIGIN)
    assert r.status_code == 200, r.status_code
    return r.json()["turn"]["result"]["route"]


def controls_refused(client):
    """provider-controls：控制設定不可用時雲端目標先於路由拒絕，看不到 route，改以判定端點核處置。"""
    r = client.post("/v1/chat", json={"message": FLAG, "target": CLOUD}, headers=ORIGIN)
    assert r.status_code == 503 and r.json() == {"code": "PROVIDER_CONTROLS_UNAVAILABLE"}
    r = client.post("/v1/classify", json={"text": FLAG}, headers=ORIGIN)
    assert r.status_code == 200
    return r.json()["route"]


def patch(client, value, headers=JSON):
    return client.patch("/v1/settings", json={"high_risk_action": value}, headers=headers)


# D2


def test_source_default_and_runtime(stack):
    with stack.client() as c:
        assert current(c) == ("LOCAL", "DEFAULT")
        r = patch(c, "BLOCK")
        assert r.status_code == 200
        assert r.json() == {
            "high_risk_action": "BLOCK",
            "high_risk_action_source": "RUNTIME",
            "classifier_model": "qwen3:4b",
        }
        assert current(c) == ("BLOCK", "RUNTIME")
    assert json.loads((stack.folder / SETTING).read_text(encoding="utf-8")) == {
        "version": 1,
        "value": "BLOCK",
    }


def test_env_locks_setting(tmp_path, monkeypatch):
    monkeypatch.setenv("HYBRID_HIGH_RISK_ACTION", "BLOCK")
    stack = Stack(tmp_path, monkeypatch)
    stack.write(saved("LOCAL"))
    with stack.client() as c:
        assert current(c) == ("BLOCK", "ENV")
        r = patch(c, "LOCAL")
        assert (r.status_code, r.json()) == (409, {"code": "SETTING_LOCKED"})
        assert chat_route(c) == ("BLOCK", None)
    assert (stack.folder / SETTING).read_bytes() == saved("LOCAL")
    assert stack.sent == []


# D1


def test_patch_persists_across_restart(stack):
    with stack.client() as c:
        assert patch(c, "BLOCK").status_code == 200
    with stack.client() as c:
        assert current(c) == ("BLOCK", "RUNTIME")
        assert chat_route(c) == ("BLOCK", None)
    assert stack.sent == []


@pytest.mark.parametrize("fault", ["replace", "storage_unavailable"])
def test_patch_write_failure_keeps_old_value(stack, monkeypatch, fault):
    from hybrid_gateway import runtime_settings

    with stack.client() as c:
        assert patch(c, "LOCAL").status_code == 200
        if fault == "replace":

            def broken(*args, **kwargs):
                raise OSError("合成：C:/Users/合成/不准記錄")

            monkeypatch.setattr(runtime_settings.os, "replace", broken)
        else:
            # 模擬另一程序持鎖：lifespan 此時同時拿不到設定組（storage-isolation D1）。
            c.app.state.settings_available = False
        r = patch(c, "BLOCK")
        assert (r.status_code, r.json()) == (503, {"code": "SETTINGS_UNAVAILABLE"})
        assert current(c) == ("LOCAL", "RUNTIME")
        assert chat_route(c)[0] == "LOCAL"
    assert (stack.folder / SETTING).read_bytes() == saved("LOCAL")
    assert sorted(p.name for p in stack.folder.iterdir()) == [SETTING]
    assert stack.sent == []


# D3

CORRUPT = {
    "非 JSON": b"{",
    "非 UTF-8": b"\xff\xfe\x00",
    "值列舉外": saved("ALLOW"),
    "小寫": saved("block"),
    "多一鍵": json.dumps({"version": 1, "value": "LOCAL", "x": 1}).encode(),
    "版本 2": json.dumps({"version": 2, "value": "LOCAL"}).encode(),
    "陣列": b'["LOCAL"]',
    "超過 1 KiB": json.dumps({"version": 1, "value": "LOCAL"}).encode() + b" " * 1024,
}


def break_storage(case, stack, monkeypatch):
    from hybrid_gateway import runtime_settings

    if case in CORRUPT:
        stack.write(CORRUPT[case])
    elif case == "讀取 PermissionError":
        stack.write(saved("LOCAL"))

        def denied(path):
            raise PermissionError("合成")

        monkeypatch.setattr(runtime_settings, "_open", denied)
    elif case == "已存 BLOCK 後資料根不可用":
        stack.write(saved("BLOCK"))
        real = app_module.secure_directory

        def unavailable(path, *args, **kwargs):
            if path == stack.data_dir:
                raise VaultUnavailable()
            return real(path, *args, **kwargs)

        monkeypatch.setattr(app_module, "secure_directory", unavailable)
    elif case == "競態防線：通過檢查後設定目錄不在":
        # 真實 secure_directory 會重建目錄（刪目錄＝刪檔，回到 DEFAULT 屬認可的回滾）；
        # 這裡讓它不建目錄，只驗「通過檢查後讀檔時目錄已不在」的競態防線，不是刪目錄的驗收。
        stack.write(saved("BLOCK"))
        stack.data_dir = stack.data_dir.parent / "missing-data"
        monkeypatch.setattr(app_module, "secure_directory", lambda path, *a, **k: path)


@pytest.mark.parametrize(
    "case",
    [
        *CORRUPT,
        "讀取 PermissionError",
        "已存 BLOCK 後資料根不可用",
        "競態防線：通過檢查後設定目錄不在",
        "合法 LOCAL",
    ],
)
def test_corrupt_file_falls_back_to_block(stack, monkeypatch, case):
    if case == "合法 LOCAL":
        stack.write(saved("LOCAL"))
    else:
        break_storage(case, stack, monkeypatch)
    with stack.client() as c:
        if case == "合法 LOCAL":
            # 正例：證明 lifespan 確實讀了檔，否則全部案例都會因快取初值而假綠成 BLOCK。
            assert current(c) == ("LOCAL", "RUNTIME")
            assert chat_route(c)[0] == "LOCAL"
            assert conversation_route(c) == "LOCAL"
        elif case in {"已存 BLOCK 後資料根不可用", "競態防線：通過檢查後設定目錄不在"}:
            # 設定目錄不可用時 provider-controls 亦為不可用態，雲端目標以 503 拒絕（仍零出境）。
            assert current(c) == ("BLOCK", "FALLBACK")
            assert controls_refused(c) == "BLOCK"
            if case == "已存 BLOCK 後資料根不可用":
                # 資料根不可用時會話儲存本就拒絕服務（既有行為），會話路徑不會出境。
                assert c.post("/v1/conversations", json={"target": CLOUD}, headers=ORIGIN).status_code >= 400
            else:
                cid = c.post("/v1/conversations", json={"target": CLOUD}, headers=ORIGIN).json()["id"]
                body = {"request_id": str(uuid4()), "expected_revision": 0, "message": FLAG, "target": CLOUD}
                r = c.post(f"/v1/conversations/{cid}/chat", json=body, headers=ORIGIN)
                assert r.status_code == 503 and r.json() == {"code": "PROVIDER_CONTROLS_UNAVAILABLE"}
        else:
            assert current(c) == ("BLOCK", "FALLBACK")
            assert chat_route(c) == ("BLOCK", None)
            assert conversation_route(c) == "BLOCK"
    assert stack.sent == []


def test_no_lifespan_is_block(stack):
    c = stack.client()
    assert current(c) == ("BLOCK", "FALLBACK")
    assert controls_refused(c) == "BLOCK"
    assert stack.sent == []


def test_invalid_runtime_value_is_block(stack):
    with stack.client() as c:
        c.app.state.risk_action._value = "ALLOW"
        assert chat_route(c) == ("BLOCK", None)
        assert conversation_route(c) == "BLOCK"
    assert stack.sent == []


# D4


def test_patch_takes_effect_next_request(stack):
    with stack.client() as c:
        assert patch(c, "BLOCK").status_code == 200
        assert chat_route(c) == ("BLOCK", None)
        assert conversation_route(c) == "BLOCK"
        assert patch(c, "LOCAL").status_code == 200
        assert chat_route(c) == ("LOCAL", "本地回答")
        assert conversation_route(c) == "LOCAL"
    assert stack.sent == []


def test_ollama_target_ignores_block_setting(stack):
    with stack.client() as c:
        assert patch(c, "BLOCK").status_code == 200
        assert chat_route(c, LOCAL) == ("LOCAL", "本地回答")
        assert conversation_route(c, LOCAL) == "LOCAL"
    assert stack.sent == []


def test_classify_uses_runtime_value(stack):
    with stack.client() as c:
        assert patch(c, "BLOCK").status_code == 200
        r = c.post("/v1/classify", json={"text": FLAG}, headers=ORIGIN)
        assert r.json()["route"] == "BLOCK"


# D5


def test_settings_audit_log_fields(tmp_path, monkeypatch, caplog):
    from hybrid_gateway import runtime_settings

    caplog.set_level(logging.INFO, logger="hybrid_gateway.settings")
    stack = Stack(tmp_path, monkeypatch)
    real_replace = runtime_settings.os.replace

    def broken(*args, **kwargs):
        raise OSError("合成路徑")

    with stack.client() as c:
        patch(c, "BLOCK")
        monkeypatch.setattr(runtime_settings.os, "replace", broken)
        patch(c, "LOCAL")
    monkeypatch.setattr(runtime_settings.os, "replace", real_replace)
    corrupt = Stack(tmp_path / "corrupt", monkeypatch)
    corrupt.write(b"{")
    with corrupt.client():
        pass
    monkeypatch.setenv("HYBRID_HIGH_RISK_ACTION", "LOCAL")
    locked = Stack(tmp_path / "locked", monkeypatch)
    with locked.client() as c:
        patch(c, "BLOCK")
    lines = [r.getMessage() for r in caplog.records if r.name == "hybrid_gateway.settings"]
    assert lines == [
        "setting=high_risk_action old=LOCAL new=BLOCK source=RUNTIME",
        "setting=high_risk_action write=failed",
        "setting=high_risk_action fallback=BLOCK reason=INVALID",
        "setting=high_risk_action rejected=SETTING_LOCKED",
    ]
    for line in lines:
        assert LINE.match(line), line
        assert str(tmp_path) not in line and "{" not in line and "Errno" not in line and "合成" not in line


# D6


@pytest.mark.parametrize(
    "case",
    ["外來 Host", "外來 Origin", "非迴路", "text/plain", "缺 Content-Type", "兩個 Content-Type"],
)
def test_patch_rejects_foreign_and_non_json(stack, case):
    body = b'{"high_risk_action":"BLOCK"}'
    headers = {
        "外來 Host": [("host", "evil.example:8000"), ("content-type", "application/json")],
        "外來 Origin": [("origin", "http://evil.example"), ("content-type", "application/json")],
        "非迴路": [("content-type", "application/json")],
        "text/plain": [*ORIGIN.items(), ("content-type", "text/plain")],
        "缺 Content-Type": list(ORIGIN.items()),
        "兩個 Content-Type": [
            *ORIGIN.items(),
            ("content-type", "application/json"),
            ("content-type", "application/json"),
        ],
    }[case]
    address = ("192.0.2.10", 1) if case == "非迴路" else ("127.0.0.1", 1)
    with stack.client(address=address) as c:
        r = c.request("PATCH", "/v1/settings", content=body, headers=headers)
    assert not 200 <= r.status_code < 300
    assert r.status_code in {403, 415}
    assert not (stack.folder / SETTING).exists()
    with stack.client() as c:
        assert current(c) == ("LOCAL", "DEFAULT")


def test_patch_accepts_json_with_charset(stack):
    with stack.client() as c:
        r = patch(c, "BLOCK", headers={**ORIGIN, "Content-Type": "application/json; charset=utf-8"})
        assert r.status_code == 200


@pytest.mark.parametrize(
    "body", [{}, {"high_risk_action": "ALLOW"}, {"high_risk_action": "BLOCK", "secret_key_name": 1}]
)
def test_patch_body_validation(stack, body):
    with stack.client() as c:
        r = c.patch("/v1/settings", json=body, headers=JSON)
        assert r.status_code == 422
        assert "secret_key_name" not in r.text and "ALLOW" not in r.text
        assert current(c) == ("LOCAL", "DEFAULT")
    assert not (stack.folder / SETTING).exists()
