from fastapi import FastAPI

from hybrid_gateway import __version__

app = FastAPI(title="hybrid_agent gateway", version=__version__)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    # 只回報行程存活；Ollama 可達性屬就緒檢查，由 risk-gate-mvp 卡定義 /readyz
    return {"status": "ok", "version": __version__}
