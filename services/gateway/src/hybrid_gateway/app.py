from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from hybrid_gateway import __version__

# src/hybrid_gateway/app.py → 倉根 apps/web/dist（npm run build 產出）
DEFAULT_WEB_DIST = Path(__file__).resolve().parents[4] / "apps" / "web" / "dist"


def create_app(web_dist: Path | None = DEFAULT_WEB_DIST) -> FastAPI:
    app = FastAPI(title="hybrid_agent gateway", version=__version__)

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        # 只回報行程存活；Ollama 可達性屬就緒檢查，由 risk-gate-mvp 卡定義 /readyz
        return {"status": "ok", "version": __version__}

    # 前端與 API 同源供應（web-console 決策 1）。不在 / 掛 StaticFiles：它會吞掉所有未命中的路徑，
    # 使 create_app 之後才註冊的 /v1 路由在前端建置過的機器上一律 404（CI 不建置前端，測不出來）
    index = web_dist / "index.html" if web_dist is not None else None
    if index is not None and index.is_file():
        assets = web_dist / "assets"
        if assets.is_dir():
            app.mount("/assets", StaticFiles(directory=assets), name="web-assets")

        @app.get("/", include_in_schema=False)
        def web_index() -> FileResponse:
            return FileResponse(index)

    return app


app = create_app()
