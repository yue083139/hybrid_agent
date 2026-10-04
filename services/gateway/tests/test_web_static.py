from fastapi.testclient import TestClient

from hybrid_gateway.app import create_app


def test_serves_built_frontend_at_root(tmp_path):
    (tmp_path / "index.html").write_text("<!doctype html><title>hybrid_agent</title>", encoding="utf-8")
    client = TestClient(create_app(web_dist=tmp_path))
    r = client.get("/")
    assert r.status_code == 200
    assert "hybrid_agent" in r.text


def test_api_routes_not_shadowed_by_static_mount(tmp_path):
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    (tmp_path / "healthz").write_text("static-file-should-not-win", encoding="utf-8")
    client = TestClient(create_app(web_dist=tmp_path))
    r = client.get("/healthz")
    assert r.json()["status"] == "ok"


def test_starts_without_built_frontend(tmp_path):
    client = TestClient(create_app(web_dist=tmp_path / "missing"))
    assert client.get("/healthz").status_code == 200
    assert client.get("/").status_code == 404
