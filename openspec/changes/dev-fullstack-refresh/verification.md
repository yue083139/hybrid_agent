# dev-fullstack-refresh 驗證實錄

## 先紅驗收

uv run --project services/gateway pytest -q ops/tests/test_dev_fullstack.py
```text
8 failed, 1 passed in 0.69s
```
建置失敗／逾時、開發來源、服務提前退出、儲存故障、前端 spawn 故障、非預設 Redis 埠均先紅。來源拒絕的既有保護已綠。後續新增埠占用與不相容 Redis 負例，不將測試項缺失當實作完成。

## 引用訂正

git grep -n 'make dev' -- :/README.md :/docs :/Makefile :/apps/web/vite.config.ts 已列引用；README、onboarding 與 Makefile 更新；已封存卡與原樣評審實錄有意不改，history／secure-storage 維運指令本身仍有效。正式 .env 點名不讀、不改、不輸出；無倉外記憶檔。

## 提案及定點驗收

架構提案回報 proposal-dispatch-arch.review-arch.md：CLEARED。
```text
All checks passed!
31 passed, 1 skipped in 6.16s
```
skip 是非 Windows 專用程序訊號測試。後續補 gateway 無效埠負例，不能提前列入此計數。

## 真 make dev

```text
VITE v8.3.2 ready in 294 ms
GET /healthz 200
GET /readyz 200
GET /v1/settings 200
GET /v1/keys 200
GET /v1/conversations 200
全棧已就緒：http://127.0.0.1:5173（前端熱更新／後端自動重載）
```
node probes/dev_fullstack_hmr.mjs：原 CSS 逐位元還原。
```json
{"css_hmr_event":true,"css_http":200}
```
可用瀏覽器清單為空，未完成真人畫面操作；WebSocket 事件驗收不冒充視覺驗收。

## 真棧訂正：Windows 後端重載

原 --reload 方案實測被證偽，首版探針原樣：
```json
{"backend_worker_changed":false,"ready_http":200,"conversation_after_reload_http":200,"cleanup_http":204}
```
程序輸出有 StatReload detected changes，但 worker 仍為原 PID。本機 uvicorn/supervisors/basereload.py 的 Windows restart 使用 CTRL_C_EVENT 後無期限 join；此啟動環境不能以該訊號完成重啟。design D1 回稿改為開發主程序輪詢 src、先關閉原 owned 程序樹、再重開與驗就緒。實測失敗不當作通過，不修改第三方套件。
修復定點測試：37 passed, 1 skipped in 7.08s；後端新建／移除及重載失敗均由 snapshot 差異及負例守住。
