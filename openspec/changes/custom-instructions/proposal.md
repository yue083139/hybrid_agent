# 自訂指示 v0.2

版本：v0.2（依提案輪雙通道評審修訂：紅隊 B1、M2、M3、m1、m2；架構 M1、M2、m3、m4；修訂對照見 design 抬頭）
檔位：S（自訂指示進模型可見面且隨請求出境＝出境路徑；金鑰庫資料庫 migration；`contracts/` 變更）；主人：@yue083139；狀態：實作完成，待實作輪雙通道評審（落點與偏離見 design「實作落點與偏離」）；契約差異（`contract-delta.md`）照負責人 2026-12-09「全部批准」範圍適用，實作前仍依序套用。
評審閉環否：提案輪雙通道已評（紅隊 NOT CLEARED 1B/2M/2m、架構 NOT CLEARED 0B/2M/2m），v0.2 已依藥方改稿（含協調者裁拿掉升版備份 HTTP 端點）；v0.2 兩通道回驗皆 CLEARED，提案定稿。實作輪雙通道待派（本會話不派）。測試與門禁綠否：實作各段 `make gate-pr` 綠後才提交；真棧實錄 `probes/results/2026-12-09-custom-instructions-live.txt`；提案前探針 `probes/custom_instructions_probe.py` 已跑，原樣輸出 `probes/results/2026-12-09-custom-instructions-probe.txt`（記錄現況，不是驗收）；`make gate-docs` 見 tasks 0.2。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-160～M-169，皆 uncovered，守門皆「計畫新增」；不改既有行。

1. 選「自訂指示當成一段獨立內容走完整判定鏈（含規則層注入與偵測器），儲存時判一次、送出時以『指示雜湊＋名單』為鍵查記憶體快取，鍵不符當場重判；判定失敗不入快取；每則另以當下會話／當則標記字面值做確定性比對（deny 命中扣下、mask 命中遮罩）」／代價：重啟或改名單後第一則多兩次本地模型呼叫；判定器持續故障時每則都重試；合法指示可能被注入規則誤判（探針 CI06 命中 R9）／可被「改名單後送出未重判」「判定器恢復後指示仍被扣下」「會話標為遮罩的字面值經系統欄位原文出境」證偽。
2. 選「SAFE 原文附帶、SENSITIVE 遮罩後附帶（占位符與訊息不撞號、共用還原表）、HIGH_RISK 與判定失敗一律不附帶，訊息本身照自己的判定出境，回應帶 `instructions_status=WITHHELD`」／代價：使用者在指示被扣下時得到不按指示的回答（介面提示）／可被「判定器故障時轉接器任一參數含指示原文」證偽。
3. 選「以供應商原生系統欄位附帶（OpenAI `instructions`、Anthropic `system`、Gemini `system_instruction`、Ollama `role=system`），本機回答與雲端同口徑附帶，訊息的分類請求不含指示文字」／代價：三家轉接器各改一處呼叫參數；高危指示在本機回答也不生效／可被「訊息的分類或注入偵測請求含指示文字」「雲端呼叫的使用者內容欄含指示」「高危指示＋本機回答後切回雲端，下一輪參數含指示內容」證偽。
4. 選「存在金鑰庫 SQLite 新表 `custom_instructions`（Fernet 加密，`user_version` 1→2，升版前留帶時間戳的備份，啟動日誌與維運文件提示刪除），上限 1500 字，不入 localStorage；稽核只記等級、類別、原因碼與狀態」／代價：舊版 gateway 讀到版本 2 的金鑰庫會判竄改而整庫不可用（降版須還原備份）；備份含舊金鑰密文，要使用者自行刪／可被「升版沿用舊備份」可被「瀏覽器 storage 出現指示文字」「日誌含指示任一字」「1501 字回 200」證偽。

## 負責人 2026-12-09 裁定（原話照錄）

- 「增加設定頁面可設定的各項常用功能 可另立卡 參考openai claude gemini的介面…或參考開源harness」
- 勾選本卡項目（自訂指示／系統提示，對標研究 `docs/reviews/settings-page-benchmark.md` 第二批第 8 項）。
- 「一次全部做完 全部批准」——批准範圍＝本卡提案定稿版的契約差異（`contract-delta.md`）與下列未決照「我傾向」處理。

## 未決（照「我傾向」實作，負責人可改判）

1. 指示含高危時是否改為「整則不出境」而非「只扣下指示」（design D2）。我傾向只扣下指示：訊息有自己的判定，扣指示已達零出境；整則擋會讓一段寫壞的指示癱瘓所有雲端對話。不阻塞。
2. 是否提供對指示的人工覆寫（比照 ADR-0005）。我傾向不提供：指示是常駐內容，覆寫一次等於每則都出境，與 ADR-0005「逐則知情」不合；使用者改寫指示即可。不阻塞。
3. 上限 1500 字是否分「關於我／回答方式」兩欄（ChatGPT 做法）。我傾向單欄：判定與附帶都以單段處理最簡單，兩欄之後要加只動介面與儲存格式。不阻塞。

## Why

對標研究（`docs/reviews/settings-page-benchmark.md` 1.3、第二批第 8 項）顯示 ChatGPT、Claude、Gemini、Open WebUI 都有常駐的自訂指示；本專案目前每則都要重打偏好。但自訂指示每則都會附帶出境，若不經判定，使用者在指示裡寫下的公司代號、信箱或機密專案名會每則原文出境，而且繞過逐則判定（探針 CI09、CI10 分別判 SENSITIVE、HIGH_RISK）。所以它必須像訊息一樣經判定、遮罩與 fail-closed，並且不能讓指示反過來影響訊息的判定。

## What Changes

- **新端點** `GET｜PUT｜DELETE /v1/custom-instructions`：讀、寫（`text` ≤ 1500 字、`enabled`）、刪；`PUT` 當場判定並回傳判定摘要（等級、原因碼、類別、標示），供設定頁顯示。
- **判定**（design D1、D3、D8）：同 `risk.classify`、同名單；結果只存行程記憶體快取，鍵＝SHA-256(指示)＋當下名單；送出時鍵不符即重判；判定失敗類結果不入快取；每則以當下標記字面值確定性比對；判定失敗、逾時、名單不可用 ⇒ 視同高危。
- **附帶**（design D2、D5、D6、D7）：雲端與本機回答同口徑，依指示當則等級原文／遮罩／不附帶；占位符與訊息雙向避開；`ChatResponse` 新增選填 `instructions_status`（`NONE`｜`APPLIED`｜`APPLIED_MASKED`｜`WITHHELD`），由 `dispatch` 在最終路由定下後算出。
- **保存**（design D4）：金鑰庫新表 `custom_instructions`，同一把主金鑰 Fernet 加密；migration 1→2；升版備份 `vault.db.pre-v2-<時間戳>` 的提示只走啟動日誌與維運文件（不新增 HTTP 端點）、刪除指令 `storage_ops delete-vault-backup`、`migrate-vault` 列出不搬。
- **稽核**（design D9）：寫入一行、每則請求行加 `instructions=<狀態>`；不記內容、長度、雜湊。
- **web**：設定頁新增「自訂指示」區（文字框、字數、啟用開關、判定結果與標示）；對話結果在 `WITHHELD`／`APPLIED_MASKED` 時顯示一行提示。
- **契約**：見 `contract-delta.md`（基於 override-three-choices 的 0.5.0 之後）。

## Capabilities

### New Capabilities

- `custom-instructions`：自訂指示的保存、判定、附帶、稽核與介面。

### Modified Capabilities

- `egress-routing`：雲端與本地回答附帶自訂指示的規則（ADDED 一條，不改既有條文）。

## Impact

- gateway：`vault.py`（新表、migration、`validate_existing` 版本 2、升版備份）、`storage_ops.py`（`delete-vault-backup`、`migrate-vault` 列出備份）、`rules.py`（`mask` 的 `reserved`）、`risk.py` 與 `conversation_context.py`（訊息遮罩的 `reserved`）、新增 `instructions.py`（快取、判定、附帶決定）與 `api/instructions.py`、`egress.py`（`dispatch` 收已決定的附帶內容）、`providers.py`（三家系統欄位）、`ollama_client.py`（`answer` 加 system 訊息）、`models.py`（`instructions_status`）、`app.py` 與 `api/conversations.py`（稽核欄位、取指示）。不新增依賴。
- web：`SettingsPage.tsx`、`api.ts`、`ChatResult.tsx`；不新增 localStorage 鍵。
- 契約：`contracts/openapi.yaml` 依 `contract-delta.md`。
- 文件：`docs/secure-storage-operations.md` 新增「升版備份」段（版本 2、降版只能還原備份、刪除金鑰或懷疑外洩時一併刪 `pre-v2` 備份、`migrate-vault` 不搬備份）。
