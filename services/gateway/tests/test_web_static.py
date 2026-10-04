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


def test_routes_registered_after_create_app_still_reachable(tmp_path):
    # 後續卡可能在模組層對 app 註冊 /v1 路由；前端已建置時不得被靜態檔吞成 404
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    app = create_app(web_dist=tmp_path)

    @app.get("/v1/late")
    def late() -> dict[str, str]:
        return {"ok": "yes"}

    r = TestClient(app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1)).get("/v1/late")
    assert r.status_code == 200 and r.json() == {"ok": "yes"}


def test_serves_built_assets(tmp_path):
    (tmp_path / "index.html").write_text("x", encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    client = TestClient(create_app(web_dist=tmp_path))
    assert client.get("/assets/app.js").text == "console.log(1)"
    # httpx 會先把 /assets/../index.html 正規化成 /index.html：此行驗的是「dist 根目錄除 / 以外不對外供應」，
    # 不是路徑穿越（穿越由 StaticFiles 自身防護，對抗評審以未正規化的原始路徑實測皆 404）
    assert client.get("/assets/../index.html").status_code == 404
