# dev-fullstack-refresh v0.1

檔位：B；主人：@yue083139。產品現在需要：負責人實測發現 make dev 仍供應舊 dist，並要求一條指令刷新全棧。
選擇 Vite 熱更新入口 5173／代價增加一個程序／可由改前端後仍顯示舊畫面證偽。
選擇啟動時重建 dist 與 gateway 自動重載／代價增加建置時間／可由舊產物或後端改動不生效證偽。
選擇檢查會話 Redis 與本機端點／代價需要 Docker 與已初始化金鑰／可由會話 API 503 卻回報就緒證偽。
選擇只清理本次建立的開發程序／代價 Redis 持續保存／可由既有 Ollama 被停止證偽。
矩陣落點：eval/acceptance/matrix.yaml 新增 M-081 全棧刷新與 M-082 故障清理。

## Why

重新啟動後端不會更新靜態前端；使用者無法取得已合入的會話及連線測試功能。開發入口需同時提供最新畫面、後端重載與可驗證的本機依賴。

## What Changes

- make dev 先建置前端，再準備 Redis、既有安全 Ollama、gateway 與 Vite；列印 5173 熱更新入口。
- Vite 代理採同一 gateway 埠，保留 changeOrigin；gateway 僅增加固定 loopback 開發來源。
- 埠占用、建置失敗、儲存未初始化與服務提前退出均明確失敗；清理本次開發程序。
- 沿用儲存初始化、憑證保管與風險判定；雲端測試只在顯式驗收時執行，不在每次啟動自動呼叫。

## Capabilities

### New Capabilities
- `dev-fullstack`: 一條指令啟動與刷新本機全棧，具備依賴驗證及失敗清理。

### Modified Capabilities
無。

## Impact

ops/dev.py、ops/tests/test_dev.py、apps/web/vite.config.ts、Makefile、README.md、docs/onboarding.md、驗收矩陣。不修改 contracts、migration、egress、分類規則、金鑰加解密。知識時點 2026-10-11；官方 Vite HMR／代理與 Uvicorn --reload 作為對標，見 design.md。
