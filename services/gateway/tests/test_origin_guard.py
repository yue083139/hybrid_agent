import pytest
from fastapi.testclient import TestClient

from hybrid_gateway.api_guard import origin_allowed
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings


@pytest.mark.parametrize(
    ("client", "headers", "allowed"),
    [
        (("127.0.0.1", 1), [(b"host", b"127.0.0.1:8000")], True),
        (("::1", 1), [(b"host", b"localhost:8000"), (b"origin", b"http://localhost:8000")], True),
        (("192.0.2.1", 1), [(b"host", b"127.0.0.1:8000")], False),
        (("127.0.0.1", 1), [(b"host", b"evil.example:8000")], False),
        (("127.0.0.1", 1), [(b"host", b"127.0.0.1:8000"), (b"origin", b"null")], False),
        (("127.0.0.1", 1), [(b"host", b"127.0.0.1:8000"), (b"host", b"evil.example")], False),
    ],
)
def test_source_boundary(client, headers, allowed):
    assert origin_allowed({"client": client, "headers": headers}, Settings(_env_file=None)) is allowed


def test_development_origin_must_be_explicitly_allowed():
    scope = {
        "client": ("127.0.0.1", 1),
        "headers": [(b"host", b"127.0.0.1:8000"), (b"origin", b"http://127.0.0.1:5173")],
    }
    assert not origin_allowed(scope, Settings(_env_file=None))
    assert origin_allowed(scope, Settings(_env_file=None, allowed_origins="http://127.0.0.1:5173"))


def test_503_ready_before_warmup_and_after_failure():
    import httpx

    app = create_app(
        settings=Settings(_env_file=None), ollama_transport=httpx.MockTransport(lambda r: httpx.Response(503))
    )
    with TestClient(app) as client:
        assert client.get("/readyz").json() == {"code": "NOT_READY"}
