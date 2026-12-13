# 啟動時設定組與金鑰會話組各自失敗 v0.2

檔位：S（出境路徑：高危處置的生效值；憑證：金鑰庫啟動可用性）；主人：@yue083139；狀態：提案＋實作 v0.2（雙通道第 1 輪皆 CLEARED 0B/0M/3m，次要全落），待負責人裁。
1. 選「啟動檢查分三組：資料根組（生命週期鎖＋資料根目錄）壞則三組皆停；設定組（設定目錄）與金鑰會話組（金鑰庫目錄、備份目錄、遷移未完成標記）互不拖累」／代價是遷移未完成時設定仍可讀寫／可被「金鑰會話組任一失敗後，設定生效值不等於設定檔所存值」或「設定組失敗後金鑰庫或會話不可用」證偽。
2. 選「設定三個寫入端點改看專屬旗標 `settings_available`（＝本次 lifespan 通過設定目錄檢查），不再看 `storage_available`」／代價是兩支既有測試的「模擬另一程序持鎖」改設新旗標／可被「金鑰庫遷移未完成時設定 PATCH 回 503」或「設定目錄不可用時任一設定寫入回 200」證偽。
3. 選「架構守衛改掃匯點：`classify` 第三參數與 `prepare_context` 第四參數只能是 `state.risk_action.current()`（接收者限 `state`／`*.state`），以字串取匯點與轉交者重綁參數皆判紅，兩個有意例外綁檔名與形狀」／代價是新增合法呼叫形狀時要改守衛／可被「任一不經 `current()` 的值流進 `classify` 而守衛仍綠」證偽。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-220、M-221、M-222。

## Why
settings-risk-action 實作輪留下三條 followup（`openspec/changes/settings-risk-action/tasks.md` 5.3～5.5）：
- 5.4：設定目錄的 `secure_directory` 與金鑰庫在同一個 `try`，設定目錄一出錯，金鑰庫與會話整個停用（`services/gateway/src/hybrid_gateway/app.py` 修正前「except VaultUnavailable:」）。
- 5.3：金鑰庫遷移未完成標記使 `storage_available` 為假，高危處置連帶落 `BLOCK`／`FALLBACK`，設定也無法寫。
- 5.5：守衛 `risk_action_reads` 只抓 `.high_risk_action` 屬性，`getattr`、`model_dump`、寫死值都繞得過。
修正前實錄（`tests/test_storage_isolation.py`，4 failed）：遷移未完成與備份目錄不可用兩案設定讀回 `('BLOCK', 'FALLBACK')`，應為 `('LOCAL', 'RUNTIME')`；設定目錄不可用時 `GET /v1/keys` 回 503、建立會話失敗。

## 產品現在要不要
要：設定目錄權限出錯是可修的單點問題，不該讓使用者連已存的 API 金鑰與全部會話都看不到；反向的遷移未完成情境，使用者已存的高危處置被靜默改成 BLOCK，設定頁也改不動。成本：`app.py` 一段重排與三個路由一行，無契約、無 migration 變更。

## 不在本卡
- 不改遷移未完成時金鑰庫與會話的停寫行為（`docs/secure-storage-operations.md`「服務停用」仍成立於金鑰與會話）。
- 不改契約：`FALLBACK` 成因細分仍為 settings-risk-action 5.2。
