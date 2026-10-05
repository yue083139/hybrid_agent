"""金鑰端點只回末四碼，輸入與 OS 故障不回顯明文。"""

import base64
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.vault import Vault

KEY = "sk-" + "0" * 24


@pytest.fixture
def client(tmp_path):
    vault = Vault(tmp_path / "vault.db", base64.urlsafe_b64encode(b"0" * 32))
    app = create_app(
        settings=Settings(_env_file=None),
        vault=vault,
        ollama_transport=httpx.MockTransport(lambda r: httpx.Response(503)),
    )
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1)) as c:
        yield c


def test_put_list_delete_with_same_origin_and_no_plaintext(client, caplog):
    caplog.set_level(logging.INFO)
    headers = {"Origin": "http://127.0.0.1:8000"}
    assert all(not s["configured"] for s in client.get("/v1/keys").json()["keys"])
    put = client.put("/v1/keys/openai", json={"api_key": KEY}, headers=headers)
    assert put.status_code == 200
    assert set(put.json()) == {"provider", "configured", "last4", "updated_at"}
    assert put.json()["last4"] == "0000" and KEY not in put.text
    result = client.get("/v1/keys")
    assert result.json()["keys"][0]["configured"] and KEY not in result.text
    for _ in range(2):
        deleted = client.delete("/v1/keys/openai", headers=headers)
        assert deleted.status_code == 204 and deleted.content == b""
    assert not client.get("/v1/keys").json()["keys"][0]["configured"]
    assert KEY not in caplog.text


@pytest.mark.parametrize(
    "payload", [{"api_key": "0" * 4}, {"api_key": KEY + " "}, {"api_key": KEY, "extra": KEY}, {KEY: KEY}]
)
def test_invalid_input_never_echoes(client, payload):
    result = client.put("/v1/keys/openai", json=payload)
    assert result.status_code == 422 and KEY not in result.text
    assert all(set(e) == {"loc", "type"} for e in result.json()["detail"])


def test_media_provider_and_foreign_origin_rejected(client):
    assert (
        client.put("/v1/keys/openai", content=KEY, headers={"Content-Type": "text/plain"}).status_code == 415
    )
    assert client.put("/v1/keys/ollama", json={"api_key": KEY}).status_code == 422
    assert (
        client.put(
            "/v1/keys/openai", json={"api_key": KEY}, headers={"Origin": "https://evil.example"}
        ).status_code
        == 403
    )


def test_no_master_all_vault_operations_503(tmp_path):
    app = create_app(
        settings=Settings(_env_file=None, vault_path=tmp_path / "vault.db"),
        ollama_transport=httpx.MockTransport(lambda r: httpx.Response(503)),
    )
    with TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1)) as client:
        for method, path, kwargs in [
            ("get", "/v1/keys", {}),
            ("put", "/v1/keys/openai", {"json": {"api_key": KEY}}),
            ("delete", "/v1/keys/openai", {}),
        ]:
            response = getattr(client, method)(path, **kwargs)
            assert response.status_code == 503 and response.json() == {"code": "VAULT_UNAVAILABLE"}
