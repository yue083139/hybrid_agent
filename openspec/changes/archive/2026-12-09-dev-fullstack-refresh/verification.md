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

修復後真 make dev 再次啟動成功；最終重載原樣輸出：
```json
{"backend_worker_changed":true,"ready_http":200,"conversation_after_reload_http":200,"cleanup_http":204}
```
中間探針第一次未處理重啟期間暫時無監聽，回 CalledProcessError；改成正常輪詢空窗後成功。留下的唯一合成會話已以其 ID 與當前 revision 清理，previous_synthetic_cleanup_http=204；不刪既有會話。

## 真供應商通路

原樣結果：probes/results/dev-fullstack-runtime.json。僅使用合成算術與水果故事，不讀既有對話，不保存回答原文或金鑰。所有本次新建會話 cleanup_http=204。

| 通路 | 模型清單／連線 | 單輪 | 兩輪會話及讀回 |
|---|---|---|---|
| Ollama qwen3:4b | 本機 readyz 200 | 200 LOCAL | completed LOCAL，讀回 2 輪 |
| OpenAI gpt-6.1-sol | 200／200 | 200 CLOUD | completed CLOUD，讀回 2 輪 |
| Anthropic claude-sonnet-5-5 | 200／200 | 200 CLOUD | completed CLOUD，讀回 2 輪 |
| Gemini gemini-3.8-flash | 200／200 | 502 PROVIDER_ERROR | 第一輪 502，保存 failed 狀態並清理 |

第二輪 included_turns=1，證明前輪納入上下文；未用 LOCAL 降級冒充雲端成功。單輪 answer_present 為 true；會話結果外層不含 answer，原 JSON 外層 answer_present=false 不代表 completed turn 無回答。

Gemini 唯讀診斷仍經正式 classify 與 egress，以 read-only SQLite 連線取得既有加密庫，不更改資料。SDK generate_content 僅觀察數字 code／錯誤類型，不輸出原上游錯誤；原樣見 dev-fullstack-gemini-diagnostic.json：
```json
{"risk_level":"SAFE","sdk_error_type":"ClientError","sdk_http_code":429,"sdk_status":null,"gateway_code":"PROVIDER_ERROR"}
```
故障歸於上游拒絕（429），尚未辨識具體配額或速率限制；不宣稱換 key 可修復，不更改分類、憑證或 API 固定錯誤。
外部來源真 Vite 代理驗收 foreign_origin=403；正常 Origin 的金鑰、設定與會話皆 200。

## 原通道回驗的位元碼修復

架構 reload-recheck-arch.review-arch.md：CLEARED。對抗 reload-recheck-red.review-red.md：NOT CLEARED(0B/1M/0m)，指出同秒等長改檔仍讀舊 .pyc。主會話先新增永久負例並獨立複核：
```text
assert 'old' == 'new'
1 failed, 18 deselected in 0.84s
```
修復採每次啟動 -B 與新的 UUID pycache_prefix；-B 不寫入且新位置不讀舊快取，不實際產生需要刪除的快取目錄。保留歷史紅實錄，原對抗開方通道再定點回驗。
修復後定點輸出：38 passed, 1 skipped in 8.61s。

## 最終狀態

提案架構與 D1 原通道回驗皆 CLEARED；實作對抗與位元碼原開方回驗 bytecode-recheck-red.review-red.md 皆 CLEARED。原開方另獨立實跑兩次不同快取位置，均讀 new，位置未建立且位元碼數不增加。
最終 make gate-pr，退出碼 0，原樣摘要：
```text
All checks passed!
521 passed, 1 skipped in 83.40s (0:01:23)
136 passed, 1 skipped in 14.64s
Test Files 8 passed (8)
Tests 61 passed (61)
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 18 passed, 0 failed (18 items)
gate-agents: 0 處漂移
```
兩個 skip 皆為非 Windows 專用驗收，不列為已跑。全量分類品質 gate-eval 非本 B 檔門禁，本卡未重跑，不沿用他卡結果認綠。
最終真 make dev：5173 前端 HMR、8000 gateway、16379 Redis、11434 本機 Ollama 均在 loopback；再觸發 app.py 時間變動仍 backend_worker_changed=true、ready_http=200、conversation_after_reload_http=200、cleanup_http=204。
可用 UI 瀏覽器清單為空，未宣稱人工畫面驗收；有 API、Vite WebSocket 與 Python 真程序證據。修改留在 feat/dev-fullstack-refresh，未推送、未合併；本次開發服務仍運行於 5173。
逐項狀態：提案評審綠；實作評審及開方回驗綠；gate-pr 綠；前後端重載及本機核心端點綠；Ollama／OpenAI／Anthropic 單輪及多輪綠；Gemini 模型清單與連線綠、生成紅（上游 429，具體額度／速率原因未辨識）；視覺 UI 未跑。
不都綠，紅在 Gemini 真生成、歸因上游 HTTP 429
