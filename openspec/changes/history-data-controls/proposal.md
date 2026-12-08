# 會話資料控制：保留期限、刪除全部與匯出

版本：v0.3

檔位：S（資料寫入與刪除、契約、明文匯出離開加密庫）；主人：@yue083139；狀態：v0.3 提案定稿（兩通道回驗 CLEARED）；實作待 override-three-choices（0.5.0）實作完成後從其分支接續。
評審閉環否：提案輪紅隊 NOT CLEARED（1B/2M/2m）、架構 NOT CLEARED（1B/2M/1m），v0.2 已逐條落稿；v0.2 回驗紅隊仍 NOT CLEARED（B1 殘留）、架構 NOT CLEARED（0B/1M/1m），v0.3 已落稿；v0.3 回驗紅隊 CLEARED、架構 CLEARED，提案輪閉環（架構 followup「重置條件收窄為設定鍵無法以目前金鑰解密」已採納進 D4）；測試與門禁綠否：本稿只含文件與探針，`make gate-docs` 見 PR。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-140～M-147（本批同改）；M-148、M-149 保留不用。
批准範圍：負責人 2026-12-09 原話「增加設定頁面可設定的各項常用功能 可另立卡 參考openai claude gemini的介面…或參考開源harness」，勾選本卡（會話保留期限、刪除全部會話、匯出全部會話），並裁「一次全部做完 全部批准」。批准範圍＝本卡提案定稿版的 contract-delta.md 與下列「我傾向」的未決。

1. 選「保留期限＝不限／30／90／365 天，預設不限，到期以最後一則已定案訊息時間判準，只有租約仍有效者免到期；讀取路徑先邏輯隱藏、再由啟動與每小時清掃以會話與設定雙密文 CAS 物理刪除」／代價：每次讀取多一次到期判斷，系統時鐘前跳會提早刪／可被「清掃失敗時到期會話仍可讀取、續聊或匯出」「改期限後清掃仍以舊天數刪除」證偽（D1–D3）。
2. 選「刪除全部＝單一 Lua 原子刪除全部會話鍵＋WAITAOF＋序列化且以 aof_rewrites 計數證明的 AOF 重寫＋刪受管備份；只依賴 Redis 可用，不檢查進行中請求、不動金鑰庫、會話金鑰與 `<data_dir>/settings/`」／代價：進行中請求的雲端呼叫若已送出無法撤回，只保證不復活／可被「刪到一半留下部分會話」「刪後 AOF 檔仍含舊密文卻回 compacted=true」「金鑰庫或 settings 目錄雜湊改變」證偽（D4–D6）。
3. 選「匯出＝同源 POST 下載單一 JSON，預設遮罩版——不輸出任何助手回答，只輸出未遮罩直接出境（route=CLOUD）且非覆寫輪次的使用者訊息並以全會話敏感子字串聯集替換；含原文版須帶 `confirm_plaintext: true` 並經介面二次確認；匯出模組不得匯入出境程式」／代價：遮罩版只剩問句與中繼資料，要回答須用含原文版／可被「遮罩版出現任一輪敏感原文（含跨輪回聲）」「未確認即回原文」「匯出路徑呼叫雲端轉接器」證偽（D7–D9）。
4. 選「刪除與清掃只記計數型稽核日誌，不記標題、ID 或內容」／代價：事後無法知道刪了哪幾筆／可被日誌擷取中出現合成標題或訊息證偽（D10）。

## Why

`openspec/specs/persistent-conversations/spec.md:55`「live 紀錄 SHALL 保留至手動刪除」：目前只能逐筆刪除，機密對話若忘了刪就永久留在本機；刪 N 筆需 N 次操作，探針實錄中途失敗即留下半刪狀態（`sequential_delete_outcomes: OK,OK,HISTORY_UNAVAILABLE,OK,OK`）。也沒有把自己資料帶走的方法。對標見 design「對標」節：Gemini 提供 3／18／36 個月自動刪除、ChatGPT 與 Open WebUI 有刪除全部、Claude 與 Open WebUI 有匯出。

merge 第三問：需求屬**推得**（docs/reviews/settings-page-benchmark.md 第 2、4 節列為第二批 S 卡），負責人 2026-12-09 勾選立卡；引入成本為三個端點、一個 Redis 設定鍵與一個背景清掃工作，實測數字待實作輪補。

## What Changes

- 新增會話保留期限設定（不限／30／90／365 天，預設不限），存於本機 Redis 的加密設定鍵；到期會話在讀取、列表、續聊、改名與匯出路徑一律視為不存在，啟動時與執行中每小時清掃物理刪除。
- 新增「刪除全部會話」：介面二次確認（輸入確認字），API 必帶固定確認字；原子刪除全部會話、重寫 AOF、刪除受管備份；金鑰庫、OS 金鑰環的兩把主密鑰、保留期限設定與 `<data_dir>/settings/` 下其他卡的設定檔不受影響。
- 新增「匯出全部會話」：同源下載單一 JSON（`hybrid_agent.history-export` v1），預設遮罩版（不含助手回答，只含 route=CLOUD 且非覆寫輪次的使用者訊息，以全會話敏感子字串聯集替換）；含原文版需明確確認。檔案由瀏覽器直接存到本機，不經任何雲端。
- 單筆刪除行為不變；新增 AOF 重寫，使已刪會話的舊密文在下一次清掃時從 live AOF 移除。
- 新增錯誤碼 `HISTORY_CONFIRMATION_REQUIRED`（422）；HistoryGuard 的 JSON 媒體類型檢查擴及 PUT。
- 稽核：刪除全部、清掃、改保留期限與匯出各記一行計數型日誌。

## Capabilities

### New Capabilities

（無）

### Modified Capabilities

- `persistent-conversations`：保留期限、刪除全部、匯出、AOF 重寫與備份邊界。
- `web-console`：設定頁「資料控制」區塊。

## Impact

- gateway：`history.py`、`history_redis.py`、`history_ops.py`、`api/conversations.py`、`app.py`（lifespan 清掃工作）；新增 `history_export.py`。
- web：設定頁新增資料控制區塊與兩個確認對話框。
- 契約：見 contract-delta.md（基於 0.5.0／override-three-choices 之後套用）。
- 不影響：`/v1/chat` 單則語意、金鑰庫 `vault.py`、出境路徑 `egress.py`。
- 初始化：金鑰遺失並刪除全部後重新初始化時，一併重置殘留且無法以新金鑰解密的保留期限設定並明示；金鑰仍在時不重置。
- 依賴：override-three-choices（0.5.0）的 `USER_OVERRIDE` 輪次與 `revised_marks`，本卡實作排在其後。
- 文件：ADR-0003「活資料保留至手動刪除」一句隨本卡改寫。
