"""provider-controls 驗收（M-150～M-158）：停用供應商零出境、讀取保守值、搜尋開關與稽核；全為合成線路。"""

import asyncio
import json
import logging
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from history_helpers import MemoryBackend
from pydantic import SecretStr
from test_cloud_web_search import TOOLS, body, wire

from hybrid_gateway import egress, provider_controls
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.models import Target
from hybrid_gateway.providers import ProviderAnswer
from hybrid_gateway.vault import Vault

PROVIDERS = ["openai", "gemini", "anthropic"]
KEY = "sk-" + "0" * 40
CANARY = "合成稽核探針甲乙丙"
ALL_ON = {"web_search": True, "providers": {p: True for p in PROVIDERS}}
VERDICTS = {
    "SAFE": {"level": "SAFE", "categories": [], "reason": ""},
    "HIGH_RISK": {"level": "HIGH_RISK", "categories": ["COMPANY_CONFIDENTIAL"], "reason": "合成"},
}
MESSAGES = {"SAFE": "說明彩虹", "SENSITIVE": "通知demo@example.test", "HIGH_RISK": "合成機密段落"}


def controls(web_search=True, **disabled):
    return {"web_search": web_search, "providers": {p: not disabled.get(p, False) for p in PROVIDERS}}


class Counter:
    def __init__(self):
        self.cloud = []
        self.local = []


def local_handler(counter, verdict):
    def handler(request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(
                200, json={"details": {"format": "gguf"}, "model_info": {"general.architecture": "qwen3"}}
            )
        payload = json.loads(request.content)
        if "format" not in payload:
            counter.local.append(1)
            value = "本地合成回答"
        elif "injection" in payload["format"]["properties"]:
            value = json.dumps({"injection": False, "evidence": ""})
        elif verdict == "failure":
            return httpx.Response(503)
        else:
            value = json.dumps(VERDICTS[verdict])
        return httpx.Response(200, json={"message": {"content": value}, "done": True, "prompt_eval_count": 9})

    return handler


@pytest.fixture
def env(tmp_path, monkeypatch):
    counter = Counter()

    async def cloud(provider, model, message, secret, *, web_search=False, reasoning_effort=None):
        counter.cloud.append(("chat", provider, message, web_search))
        return ProviderAnswer(text="合成回答", sources=[])

    async def listing(provider, secret):
        counter.cloud.append(("models", provider, None, None))
        return ["synthetic-model"]

    async def probing(provider, model, secret):
        counter.cloud.append(("probe", provider, None, None))
        return {"provider": provider, "model": model, "medium": "passed", "search": "passed"}

    monkeypatch.setattr(egress, "call_provider", cloud)
    monkeypatch.setattr(egress, "list_provider_models", listing)
    monkeypatch.setattr(egress, "probe_provider_capabilities", probing)
    monkeypatch.setattr(egress, "get_secret", lambda *a, **kw: SecretStr(KEY))
    data = tmp_path / "data"
    store = ConversationStore(MemoryBackend(), Fernet.generate_key())

    def make(verdict="SAFE", file=None, raw=None):
        settings = Settings(_env_file=None, data_dir=data, high_risk_action="LOCAL")
        folder = settings.storage_paths.settings
        if file is not None or raw is not None:
            folder.mkdir(parents=True, exist_ok=True)
            text = raw if raw is not None else json.dumps({"version": 1, **file})
            (folder / provider_controls.FILE_NAME).write_text(text, encoding="utf-8")
        app = create_app(
            web_dist=None,
            settings=settings,
            history=store,
            vault=Vault(tmp_path / "vault.db", Fernet.generate_key()),
            ollama_transport=httpx.MockTransport(local_handler(counter, verdict)),
        )
        return TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1234))

    return make, counter, data


def chat(client, provider, level="SAFE"):
    return client.post(
        "/v1/chat",
        json={"message": MESSAGES[level], "target": {"provider": provider, "model": "synthetic-model"}},
    )


def conversation_chat(client, provider, message="說明彩虹"):
    row = client.post(
        "/v1/conversations", json={"target": {"provider": provider, "model": "synthetic-model"}}
    )
    assert row.status_code == 201
    row = row.json()
    return row, client.post(
        f"/v1/conversations/{row['id']}/chat",
        json={
            "request_id": str(uuid4()),
            "expected_revision": row["revision"],
            "message": message,
            "target": {"provider": provider, "model": "synthetic-model"},
        },
    )


# M-150
@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("level", ["SAFE", "SENSITIVE", "HIGH_RISK"])
def test_disabled_provider_chat_zero_calls(env, provider, level):
    make, counter, _ = env
    verdict = "HIGH_RISK" if level == "HIGH_RISK" else "SAFE"
    with make(verdict, file=controls(**{provider: True})) as client:
        result = chat(client, provider, level)
    assert result.status_code == 409 and result.json() == {"code": "PROVIDER_DISABLED"}
    assert counter.cloud == [] and counter.local == []


def test_other_providers_still_work_when_one_disabled(env):
    make, counter, _ = env
    with make(file=controls(anthropic=True)) as client:
        assert chat(client, "openai").status_code == 200
        assert chat(client, "gemini").status_code == 200
        local = client.post(
            "/v1/chat", json={"message": "說明彩虹", "target": {"provider": "ollama", "model": "q"}}
        )
    assert local.status_code == 200 and local.json()["route"] == "LOCAL"
    assert [c[1] for c in counter.cloud] == ["openai", "gemini"]


# M-151
@pytest.mark.parametrize("provider", PROVIDERS)
def test_conversation_target_disabled_fails_turn(env, provider):
    make, counter, _ = env
    with make(file=controls(**{provider: True})) as client:
        row, result = conversation_chat(client, provider)
        stored = client.get(f"/v1/conversations/{row['id']}").json()
    assert result.status_code == 409 and result.json() == {"code": "PROVIDER_DISABLED"}
    turn = stored["turns"][-1]
    assert turn["status"] == "failed" and turn["error_code"] == "PROVIDER_DISABLED"
    assert stored["target"]["provider"] == provider
    assert counter.cloud == [] and counter.local == []


# M-152
@pytest.mark.parametrize("provider", PROVIDERS)
def test_metadata_and_test_endpoints_refuse_disabled(env, provider):
    make, counter, _ = env
    with make(file=controls(**{provider: True})) as client:
        models = client.get(f"/v1/providers/{provider}/models")
        tested = client.post(f"/v1/providers/{provider}/test")
    assert models.status_code == tested.status_code == 409
    assert models.json() == tested.json() == {"code": "PROVIDER_DISABLED"}
    assert counter.cloud == []


@pytest.mark.parametrize("provider", PROVIDERS)
def test_probe_cli_entry_refuses_disabled_and_search_off(env, provider):
    _, counter, _ = env
    state = provider_controls.ProviderControls()
    state._state = provider_controls.Snapshot.of(controls(**{provider: True}))
    with pytest.raises(egress.DispatchFailure) as disabled:
        asyncio.run(egress.probe_capabilities(provider, "m", vault=object(), controls=state))
    state._state = provider_controls.Snapshot.of(controls(web_search=False))
    with pytest.raises(egress.DispatchFailure) as search_off:
        asyncio.run(egress.probe_capabilities(provider, "m", vault=object(), controls=state))
    assert disabled.value.code == "PROVIDER_DISABLED"
    assert search_off.value.code == "WEB_SEARCH_DISABLED"
    assert counter.cloud == []


def test_disable_keeps_key_and_reenable_uses_it(tmp_path, monkeypatch):
    seen = []

    async def listing(provider, secret):
        seen.append(secret.get_secret_value())
        return ["synthetic-model"]

    monkeypatch.setattr(egress, "list_provider_models", listing)
    settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    vault = Vault(tmp_path / "vault.db", Fernet.generate_key())
    app = create_app(web_dist=None, settings=settings, vault=vault)
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1234)) as client:
        assert client.put("/v1/provider-controls", json=controls(openai=True)).status_code == 200
        assert client.put("/v1/keys/openai", json={"api_key": KEY}).status_code == 200
        assert client.post("/v1/providers/openai/test").status_code == 409
        assert seen == []
        assert client.put("/v1/provider-controls", json=controls()).status_code == 200
        assert client.post("/v1/providers/openai/test").status_code == 200
    assert seen == [KEY]


# M-154
@pytest.mark.parametrize(
    "raw",
    [
        '{"version": 1, "web_search": true, "providers": {"openai": tr',
        json.dumps({"version": 1, **ALL_ON, "extra": 1}),
        json.dumps(
            {
                "version": 1,
                "web_search": True,
                "providers": {"openai": "false", "gemini": True, "anthropic": True},
            }
        ),
        json.dumps({"version": 2, **ALL_ON}),
        json.dumps({"version": 1, "web_search": True, "providers": {"openai": True, "gemini": True}}),
    ],
)
def test_corrupt_file_disables_all_cloud(env, raw):
    make, counter, _ = env
    with make(raw=raw) as client:
        assert client.get("/v1/provider-controls").json() == {"code": "PROVIDER_CONTROLS_UNAVAILABLE"}
        for provider in PROVIDERS:
            result = chat(client, provider)
            assert result.status_code == 503 and result.json() == {"code": "PROVIDER_CONTROLS_UNAVAILABLE"}
            assert client.get(f"/v1/providers/{provider}/models").status_code == 503
        local = client.post(
            "/v1/chat", json={"message": "說明彩虹", "target": {"provider": "ollama", "model": "q"}}
        )
    assert local.status_code == 200 and local.json()["route"] == "LOCAL"
    assert counter.cloud == []


@pytest.mark.parametrize("where", ["open", "secure_file"])
def test_load_os_error_disables_all_cloud(env, monkeypatch, where):
    """實作輪紅隊 m1：讀檔或收緊權限拋 OSError（非 FileNotFoundError、非格式錯）也必須落不可用態。"""
    make, counter, _ = env

    def broken(*args, **kwargs):
        raise OSError("合成 I/O 失敗")

    # 只換本模組的名稱解析，不影響 lifespan 其他設定的讀檔。
    monkeypatch.setattr(provider_controls, where, broken, raising=False)
    with make(file=ALL_ON) as client:
        assert client.get("/v1/provider-controls").json() == {"code": "PROVIDER_CONTROLS_UNAVAILABLE"}
        for provider in PROVIDERS:
            result = chat(client, provider)
            assert result.status_code == 503 and result.json() == {"code": "PROVIDER_CONTROLS_UNAVAILABLE"}
            models = client.get(f"/v1/providers/{provider}/models")
            assert models.status_code == 503 and models.json() == {"code": "PROVIDER_CONTROLS_UNAVAILABLE"}
    assert counter.cloud == []


def test_missing_file_is_factory_default(env):
    make, counter, _ = env
    with make() as client:
        assert client.get("/v1/provider-controls").json() == ALL_ON
        assert chat(client, "anthropic").status_code == 200
    assert counter.cloud == [("chat", "anthropic", "說明彩虹", True)]


def test_lifespan_not_run_means_unavailable(env):
    make, counter, _ = env
    client = make()
    result = chat(client, "openai")
    assert result.status_code == 503 and result.json() == {"code": "PROVIDER_CONTROLS_UNAVAILABLE"}
    assert counter.cloud == []


def test_put_recovers_from_unavailable(env):
    make, counter, _ = env
    with make(raw="不是 JSON") as client:
        assert client.put("/v1/provider-controls", json=ALL_ON).status_code == 200
        assert chat(client, "openai").status_code == 200
    assert len(counter.cloud) == 1


# M-155
def test_put_persists_and_reloads(env):
    make, _, data = env
    wanted = controls(web_search=False, gemini=True)
    with make() as client:
        response = client.put("/v1/provider-controls", json=wanted)
        assert response.status_code == 200 and response.json() == wanted
        assert response.headers["cache-control"] == "no-store"
    with make() as client:
        assert client.get("/v1/provider-controls").json() == wanted
    saved = json.loads((data / "settings" / provider_controls.FILE_NAME).read_text(encoding="utf-8"))
    assert saved == {"version": 1, **wanted}


@pytest.mark.parametrize("where", ["replace", "secure_file"])
def test_put_write_failure_keeps_old_value(env, monkeypatch, where):
    make, _, data = env
    path = data / "settings" / provider_controls.FILE_NAME
    with make(file=ALL_ON) as client:
        before = path.read_bytes()

        def boom(*args, **kwargs):
            raise OSError("合成寫入失敗")

        if where == "replace":
            monkeypatch.setattr(provider_controls.os, "replace", boom)
        else:
            monkeypatch.setattr(provider_controls, "secure_file", boom)
        result = client.put("/v1/provider-controls", json=controls(openai=True))
        assert result.status_code == 503 and result.json() == {"code": "PROVIDER_CONTROLS_UNAVAILABLE"}
        assert client.get("/v1/provider-controls").json() == ALL_ON
    assert path.read_bytes() == before
    assert [p.name for p in path.parent.iterdir()] == [provider_controls.FILE_NAME]


@pytest.mark.parametrize(
    "payload",
    [
        {"web_search": True, "providers": {"openai": True, "gemini": True}},
        {**ALL_ON, "extra": True},
        {"web_search": "true", "providers": ALL_ON["providers"]},
        {"web_search": True, "providers": {**ALL_ON["providers"], "ollama": True}},
    ],
)
def test_put_rejects_bad_body(env, payload):
    make, _, _ = env
    with make(file=controls(gemini=True)) as client:
        result = client.put("/v1/provider-controls", json=payload)
        assert result.status_code == 422
        assert client.get("/v1/provider-controls").json() == controls(gemini=True)


# M-156
@pytest.mark.parametrize("provider", PROVIDERS)
def test_search_off_sends_no_tools(tmp_path, monkeypatch, provider):
    sent = wire(monkeypatch, provider, [(200, body(provider, search=False))])
    settings = Settings(_env_file=None, data_dir=tmp_path / "data")
    folder = settings.storage_paths.settings
    folder.mkdir(parents=True)
    (folder / provider_controls.FILE_NAME).write_text(
        json.dumps({"version": 1, **controls(web_search=False)}), encoding="utf-8"
    )
    vault = Vault(tmp_path / "vault.db", Fernet.generate_key())
    vault.put(provider, SecretStr("0" * 32))
    from test_openai_endpoints import local_handler as safe_local

    app = create_app(
        web_dist=None,
        settings=settings,
        vault=vault,
        ollama_transport=httpx.MockTransport(safe_local("safe")),
    )
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1234)) as client:
        result = client.post(
            "/v1/chat",
            json={"message": "合成一般問題", "target": {"provider": provider, "model": "synthetic-model"}},
        )
    assert result.status_code == 200 and result.json()["sources"] == []
    assert len(sent) == 1
    assert all(name not in sent[0] for name in ("tools", "include", "tool_choice"))
    assert "請搜尋網頁" not in json.dumps(sent[0], ensure_ascii=False)
    assert TOOLS[provider]


def test_dispatch_uses_single_snapshot_for_search(env):
    _, counter, _ = env
    state = provider_controls.ProviderControls()
    state._state = provider_controls.Snapshot.of(controls(web_search=False))
    calls = []
    original = state.snapshot

    def counting():
        calls.append(1)
        return original()

    state.snapshot = counting

    class Local:
        async def answer(self, *a):
            raise AssertionError()

    from hybrid_gateway.models import ClassifyResponse
    from hybrid_gateway.risk import Decision

    decision = Decision(
        result=ClassifyResponse(level="SAFE", categories=[], spans=[], reason_code="CLEAN", route="CLOUD"),
        masked="說明彩虹",
        mapping={},
    )
    asyncio.run(
        egress.dispatch(decision, "說明彩虹", Target(provider="openai", model="m"), Local(), controls=state)
    )
    assert calls == [1] and counter.cloud == [("chat", "openai", "說明彩虹", False)]


# M-157
@pytest.mark.parametrize(
    "file", [controls(web_search=False), controls(gemini=True), controls(web_search=False, anthropic=True)]
)
@pytest.mark.parametrize("provider", PROVIDERS)
def test_classifier_failure_still_zero_cloud(env, file, provider):
    make, counter, _ = env
    with make("failure", file=file) as client:
        result = chat(client, provider)
    assert result.status_code in {200, 409}
    if result.status_code == 200:
        assert result.json()["route"] in {"LOCAL", "BLOCK"}
    assert counter.cloud == []


# M-158
def test_audit_lines_have_fixed_fields_only(env, caplog):
    make, _, _ = env
    caplog.set_level(logging.INFO)
    with make(file=controls(openai=True)) as client:
        client.post(
            "/v1/chat", json={"message": CANARY + KEY, "target": {"provider": "openai", "model": "m"}}
        )
        conversation_chat(client, "openai", CANARY)
        client.get("/v1/providers/openai/models")
        client.put("/v1/provider-controls", json=controls(web_search=False, gemini=True, anthropic=True))
    text = caplog.text
    assert CANARY not in text and KEY not in text and KEY[-4:] * 2 not in text
    refusals = [r.getMessage() for r in caplog.records if "code=PROVIDER_DISABLED" in r.getMessage()]
    assert len(refusals) == 3
    assert all(m.split()[1:] == ["code=PROVIDER_DISABLED", "provider=openai"] for m in refusals)
    assert all(m.split()[0].startswith("id=") for m in refusals)
    changes = [r.getMessage() for r in caplog.records if r.getMessage().startswith("provider_controls ")]
    assert changes == ["provider_controls web_search=off disabled=gemini,anthropic"]


def test_unavailable_refusal_logged_and_file_content_not_logged(env, caplog):
    make, _, _ = env
    caplog.set_level(logging.INFO)
    with make(raw="損毀" + CANARY) as client:
        chat(client, "gemini")
    assert CANARY not in caplog.text
    assert any(
        r.getMessage().split()[1:] == ["code=PROVIDER_CONTROLS_UNAVAILABLE", "provider=gemini"]
        for r in caplog.records
    )
