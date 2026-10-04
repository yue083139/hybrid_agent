<!-- 由 ops/sync_agents.py 從 services/gateway/CLAUDE.md 產生，勿手改；改來源後執行 make sync-agents -->
# gateway — 元件規範

- Python 3.12、uv 管理依賴（`uv sync`、`uv run pytest`）；ruff 為唯一 lint／格式工具。
- 判定、路由、遮罩、金鑰庫只在本元件內實作；web 不得複製判定邏輯（ADR-0001 決策 2）。
- 判定鏈的每個例外分支都要落到 `HIGH_RISK`，並有「雲端轉接器呼叫次數 0」的負例測試（`CLAUDE.md`「預設不出境」）。
- 日誌只記請求 id、等級、類別、路由；**不記使用者原文、不記金鑰**。
- 測試不得呼叫真雲端 API；雲端轉接器一律以假實作替換。需要本機 Ollama 的測試標 `@pytest.mark.live`，只在 `make gate` 跑。
