# dev-environment-doctor 驗收實錄

日期：2026-12-04

## 已通過

- 定點測試：`uv run --project services/gateway pytest -q -p no:cacheprovider ops/tests/test_doctor.py ops/tests/test_dev.py ops/tests/test_dev_fullstack.py` → `47 passed`。
- Ops lint：`uv run --project services/gateway ruff check ops` → `All checks passed!`。
- 前端 ESLint 與 typecheck：`make -f Makefile gate-pr` 已執行兩項，均通過。
- `gate-zh-hant` → `0 處簡體字`；`gate-secrets` → `0 findings`。
- GitHub Actions PR #35 `gate-pr`（run 47291058041）成功；CI 安裝 OpenSpec CLI 1.6.0、同步 gateway 依賴及前端套件後，`make gate-pr` 通過。
- 使用可寫的工作區暫存 uv cache 執行 `make -f Makefile doctor`：Python 3.12+、uv、uv cache、Node、前端依賴與暫存目錄通過；Redis／Docker 與不安全 Ollama 阻塞 `dev`；OpenSpec CLI 只阻塞 `gate-pr`；不安全 Ollama 阻塞 `gate-eval`。

## 未通過／未完成

- 完整 `make -f Makefile gate-pr`：Python lint、Ops lint、前端 lint/typecheck 通過；gateway 測試 `503 passed, 34 errors`。34 個錯誤都在 Windows ACL 測試 fixture 初始化時回報 `VAULT_UNAVAILABLE`。提升權限重跑仍相同，確認為目前機器的 ACL 環境阻塞；ops 測試階段因此未執行。
- 獨立執行完整 `ops/tests`：`137 passed, 6 failed, 1 skipped`。6 個失敗集中於 Windows Bash pre-push 測試的 subprocess stderr／解碼，不在本卡改動範圍。
- 本機 `gate-docs`：繁體中文與 secrets 檢查通過，但本機沒有 `openspec` 執行檔，因此 OpenSpec 驗證未執行。CI 已安裝 CLI 並通過完整 `gate-pr`。
- 本機預設 uv cache 目錄不可用；診斷能以固定提示標示，改用工作區暫存 cache 才能執行 uv 門禁。

矩陣 M-086 標記 `covered`：GitHub Actions 完整 `gate-pr` 通過，包含本卡 `ops/tests/test_doctor.py`、`ops/tests/test_dev.py` 驗收；提案架構評審與實作紅隊評審均 `CLEARED`。

分支更新時發現 `dev` 已將 M-085 分配給 `local-answer-no-deadline`，本卡矩陣項改編為 M-086。歷史派單與評審報告保留當時的 M-085 記錄，以維持原始審查軌跡。
