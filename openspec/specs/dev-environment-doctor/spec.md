# dev-environment-doctor Specification

## Purpose
本能力讓開發者在執行長時間工作前，先辨識本機暫存目錄權限、Ollama 就緒與 openspec CLI 可用性等環境狀態，並取得不誤導的修復方向。

## Requirements

### Requirement: 唯讀環境診斷
系統 SHALL 提供 `make doctor`，分別檢查 `dev`、`gate-pr`、`gate-eval` 工作流 profile，逐項回報必要條件、結果、阻塞原因及可執行的修復方向。診斷 MUST 不安裝套件、不修改權限、不啟停既有服務、不下載或預熱模型、不刪除既有資料，且不得輸出金鑰、環境變數值或使用者原文；只允許建立並清理本次唯一的暫存探針目錄。未指定 profile 時檢查全部 profile，任一阻塞即非 0；指定 profile 時只依該 profile 狀態退出。`dev` 必須檢查 Python 3.12+ 可用、uv 快取可寫、Node 前端產物依賴、Redis 服務或預設埠下可用的 Docker daemon、Python 暫存目錄、Ollama；Ollama 可由安全本機服務或可讀取的本機啟動器檔案滿足。`gate-eval` 要求安全本機 Ollama 服務已就緒；既有服務若未停用雲端，對應 profile MUST 阻塞；OpenSpec CLI 為 `gate-pr` 必要條件。

#### Scenario: 必要環境可用
- **WHEN** 開發者執行 `make doctor` 且所有 profile 的必要項均可用
- **THEN** 每項必要條件顯示通過，命令以 0 結束；未實際執行的門禁仍標示未執行

#### Scenario: 必要工具或暫存路徑不可用
- **WHEN** 必要執行檔不存在，或暫存路徑無法建立、寫入或清理本次建立的探針目錄
- **THEN** 對應項顯示失敗及修復指令，命令以非 0 結束，且不執行產品服務

#### Scenario: 工作流依賴缺失
- **WHEN** 開發者缺少某一工作流所需工具，例如 OpenSpec CLI 不存在
- **THEN** 僅將需要該工具的 profile 標為阻塞並列出修復指令，不影響其他 profile，也不把缺失依賴回報為通過

#### Scenario: Ollama 可由現有服務或本機啟動器滿足
- **WHEN** `dev` profile 執行，且安全本機 Ollama 端點已就緒或找到本機啟動器
- **THEN** 顯示 Ollama 啟動條件可滿足；缺模型時只提示 `make dev` 既有流程可能下載及預熱，不在診斷中執行

#### Scenario: 現有 Ollama 未停用雲端
- **WHEN** 本機 `/api/status` 回報 `cloud.disabled` 不是 `true`
- **THEN** `dev` 及 `gate-eval` profile 顯示阻塞與關閉既有 Ollama 後重試的指令，不啟動其他服務

#### Scenario: Ollama 不可用
- **WHEN** `dev` 或 `gate-eval` profile 需要 Ollama，但無安全本機服務且沒有本機啟動器
- **THEN** 對應 profile 顯示阻塞及修復方向；其他 profile 維持各自結果

### Requirement: 啟動前必要條件檢查
`make dev` SHALL 在前端建置、Redis／Docker 或 Ollama 啟動前執行 `dev` profile 檢查；檢查失敗時 MUST 以非 0 結束並指出修復方向。必要條件通過後，既有啟動流程可依設定啟動本機服務及下載／預熱模型。

#### Scenario: 啟動必要條件失敗
- **WHEN** `make dev` 的任一必要條件檢查失敗
- **THEN** 不得執行前端建置或啟動 Redis／Docker、Ollama、gateway、Vite 子程序，並以非 0 結束

#### Scenario: 必要條件通過
- **WHEN** 所有啟動必要條件均通過
- **THEN** `make dev` 繼續原有全棧啟動流程，診斷不更改其他服務生命週期
