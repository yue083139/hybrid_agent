from pathlib import Path

from fastapi import FastAPI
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

    # 前端與 API 同源供應（web-console 決策 1）；必須最後掛載，掛在 / 的靜態檔才不會蓋過 API 路由
    if web_dist is not None and (web_dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=web_dist, html=True), name="web")
    return app


app = create_app()
