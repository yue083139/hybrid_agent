"""已批准會話 API 的合成整合驗收，雲端只用捕獲假實作。"""

from pathlib import Path
from uuid import uuid4

import httpx
import pytest
import yaml
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from history_helpers import MemoryBackend
from jsonschema import Draft202012Validator
from pydantic import SecretStr
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012
from test_openai_endpoints import local_handler

from hybrid_gateway import egress
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.history import ConversationStore
from hybrid_gateway.providers import ProviderAnswer
from hybrid_gateway.vault import Vault


@pytest.fixture
def setup(tmp_path, monkeypatch):
    backend = MemoryBackend()
    store = ConversationStore(backend, Fernet.generate_key())
    calls = []

    async def provider(*args, **kwargs):
        calls.append(args[2])
        return ProviderAnswer(text="合成助手 demo@example.test", sources=[])

    monkeypatch.setattr(egress, "call_provider", provider)
    monkeypatch.setattr(egress, "get_secret", lambda *a, **kw: SecretStr("sk-" + "0" * 24))

    def make(mode="safe"):
        app = create_app(
            web_dist=None,
            history=store,
            vault=Vault(tmp_path / "vault.db", Fernet.generate_key()),
            settings=Settings(_env_file=None, high_risk_action="BLOCK"),
            ollama_transport=httpx.MockTransport(local_handler(mode)),
        )
        return TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1234))

    return make, backend, calls


def create(client):
    response = client.post("/v1/conversations", json={"target": {"provider": "openai", "model": "synthetic"}})
    assert response.status_code == 201
    return response.json()


def chat_body(revision):
    return {
        "request_id": str(uuid4()),
        "expected_revision": revision,
        "message": "合成問題",
        "target": {"provider": "openai", "model": "synthetic"},
    }


def test_contract_crud_and_refresh(setup):
    make, _, calls = setup
    doc = yaml.safe_load(
        (Path(__file__).resolve().parents[3] / "contracts/openapi.yaml").read_text(encoding="utf-8")
    )
    registry = Registry().with_resource(
        "urn:api", Resource.from_contents(doc, default_specification=DRAFT202012)
    )

    def validate(name, value):
        Draft202012Validator({"$ref": f"urn:api#/components/schemas/{name}"}, registry=registry).validate(
            value
        )

    with make() as client:
        row = create(client)
        validate("Conversation", row)
        path = "/v1/conversations/" + row["id"]
        renamed = client.patch(path, json={"title": "更新名稱", "expected_revision": row["revision"]})
        assert renamed.status_code == 200
        validate("Conversation", renamed.json())
        body = chat_body(renamed.json()["revision"])
        result = client.post(path + "/chat", json=body)
        assert result.status_code == 200
        validate("ConversationChatResponse", result.json())
        assert client.post(path + "/chat", json=body).json() == result.json()
        assert len(calls) == 1
        second = chat_body(result.json()["revision"])
        second["message"] = "下一則"
        assert client.post(path + "/chat", json=second).status_code == 200
        assert "demo@example.test" not in calls[1] and "合成問題" in calls[1]
        restored = client.get(path)
        validate("Conversation", restored.json())
        assert len(restored.json()["turns"]) == 2
        validate("ConversationList", client.get("/v1/conversations").json())
        assert (
            client.delete(path, params={"expected_revision": restored.json()["revision"]}).status_code == 204
        )
        assert client.get(path).json() == {"code": "CONVERSATION_NOT_FOUND"}


@pytest.mark.parametrize("failure_write", [1, 2, 3])
def test_before_generation_durability_fault_zero_cloud(setup, failure_write):
    make, backend, calls = setup
    with make() as client:
        row = create(client)
        backend.unknown_at = backend.writes + failure_write
        result = client.post("/v1/conversations/" + row["id"] + "/chat", json=chat_body(0))
        assert result.status_code == 503 and result.json() == {"code": "HISTORY_UNAVAILABLE"}
        assert len(calls) == (1 if failure_write == 3 else 0)


@pytest.mark.parametrize("mode", ["failure", "injection"])
def test_classification_failure_zero_cloud(setup, mode):
    make, _, calls = setup
    with make(mode) as client:
        row = create(client)
        result = client.post("/v1/conversations/" + row["id"] + "/chat", json=chat_body(0))
        assert result.status_code == 200 and result.json()["turn"]["result"]["route"] == "BLOCK"
        assert calls == []


@pytest.mark.parametrize(
    "mutation",
    [
        {"history": ["原文"]},
        {"system": "原文"},
        {"expected_revision": True},
        {"request_id": "not-uuid"},
        {"message": "a" * 11001},
    ],
)
def test_reject_untrusted_body_no_echo(setup, mutation):
    make, _, calls = setup
    with make() as client:
        row = create(client)
        response = client.post("/v1/conversations/" + row["id"] + "/chat", json={**chat_body(0), **mutation})
        assert response.status_code == 422 and "原文" not in response.text
        assert response.headers["cache-control"] == "no-store" and calls == []


def test_guards_and_stale_revision(setup):
    make, _, calls = setup
    with make() as client:
        row = create(client)
        path = "/v1/conversations/" + row["id"]
        for method, url in [("GET", path), ("PATCH", path), ("DELETE", path), ("POST", path + "/chat")]:
            response = client.request(
                method,
                url,
                headers={"Origin": "https://example.test", "Content-Type": "application/json"},
                json={} if method in {"POST", "PATCH"} else None,
            )
            assert response.status_code == 403 and response.headers["cache-control"] == "no-store"
        assert (
            client.post("/v1/conversations", content="{}", headers={"Content-Type": "text/plain"}).status_code
            == 415
        )
        rejected = client.post(
            "/v1/conversations",
            content="{}",
            headers={"Origin": "https://example.test", "Content-Type": "text/plain"},
        )
        assert rejected.status_code == 403 and rejected.headers["cache-control"] == "no-store"
        assert client.patch(path, json={"expected_revision": 0, "title": "新名稱"}).status_code == 200
        assert client.delete(path, params={"expected_revision": 0}).json() == {"code": "REVISION_CONFLICT"}
        assert calls == []


def test_completed_replay_ack_failure_preserves_result_without_regeneration(setup):
    make, backend, calls = setup
    with make() as client:
        row = create(client)
        path = "/v1/conversations/" + row["id"] + "/chat"
        body = chat_body(0)
        backend.unknown_at = backend.writes + 3
        assert client.post(path, json=body).status_code == 503
        backend.fail_at = backend.writes + 1
        retry = client.post(path, json=body)
        assert retry.status_code == 503 and retry.json() == {"code": "HISTORY_UNAVAILABLE"}
        assert len(calls) == 1
        backend.fail_at = None
        recovered = client.post(path, json=body)
        assert recovered.status_code == 200 and recovered.json()["turn"]["status"] == "completed"
        assert len(calls) == 1


def test_wrong_key_create_cannot_contaminate_existing_history(setup):
    make, backend, _ = setup
    with make() as client:
        create(client)
        original = client.app.state.history
        client.app.state.history = ConversationStore(backend, Fernet.generate_key())
        before = dict(backend.values)
        response = client.post(
            "/v1/conversations", json={"target": {"provider": "ollama", "model": "synthetic"}}
        )
        assert response.status_code == 503 and response.json() == {"code": "HISTORY_CORRUPT"}
        assert backend.values == before
        client.app.state.history = original
        restored = client.get("/v1/conversations")
        assert restored.status_code == 200 and len(restored.json()["conversations"]) == 1


def test_create_reuses_deleted_smallest_title_without_cloud(setup):
    make, _, calls = setup
    with make() as client:
        rows = [create(client) for _ in range(3)]
        deleted = rows[1]
        assert (
            client.delete(
                "/v1/conversations/" + deleted["id"],
                params={"expected_revision": deleted["revision"]},
            ).status_code
            == 204
        )
        replacement = create(client)
        assert replacement["title"] == "新對話 2"
        assert replacement["id"] != deleted["id"]
        assert calls == []
