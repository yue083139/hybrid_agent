# 自訂指示規格 delta v0.1（custom-instructions）

## ADDED Requirements

### Requirement: 自訂指示必須加密保存於金鑰庫，不得落地於瀏覽器

gateway MUST 將自訂指示以金鑰庫主金鑰 Fernet 加密，存於金鑰庫資料庫 `custom_instructions` 表（`user_version` 2），只允許一列；文字 MUST 為 1～1500 個 Unicode 碼位且不得只含空白，超過或空白 MUST 回 422 且不寫入、不判定。web MUST NOT 將指示寫入 localStorage、sessionStorage 或 IndexedDB。金鑰庫任一指示列解密或格式驗證失敗 MUST 使整個金鑰庫視同不可用。

#### Scenario: 加密落地
- **WHEN** 使用者以 `PUT /v1/custom-instructions` 寫入一段合成指示
- **THEN** 金鑰庫檔案的位元組 MUST NOT 含該指示文字，`GET` MUST 回傳相同文字且回應頭含 `Cache-Control: no-store`

#### Scenario: 超過上限
- **WHEN** 寫入 1501 個碼位的指示
- **THEN** 回應 MUST 為 422，金鑰庫內容與判定快取 MUST 不變，分類器呼叫次數 MUST 為 0

#### Scenario: 舊庫升級
- **WHEN** gateway 開啟 `user_version` 為 1 的金鑰庫
- **THEN** MUST 先留一份 `vault.db.pre-v2`，再於單一交易內建表並升為 2，既有金鑰與名單 MUST 仍可解密

### Requirement: 自訂指示必須經完整判定鏈，判定時機為儲存時與送出時

指示 MUST 以與訊息相同的 `classify` 判定鏈（規則層、名單、注入特徵、語意規則、本地分類模型與注入偵測器）獨立判定，使用當下的基礎名單、不含會話標記傳播；寫入時 MUST 當場判定並回傳摘要。判定摘要 MUST 只存行程記憶體，鍵為「指示 SHA-256＋名單」；送出時鍵不符或無快取 MUST 重判。指示判定 MUST NOT 設注入豁免。

#### Scenario: 名單變更後重判
- **WHEN** 指示已判 `SAFE`，之後新增一條不出境名單且其字面值出現在指示中，再送出一則 `SAFE` 訊息到雲端
- **THEN** 指示 MUST 被重判為 `HIGH_RISK`，雲端轉接器收到的系統欄位 MUST 為空，回應 `instructions_status` MUST 為 `WITHHELD`

#### Scenario: 快取命中
- **WHEN** 名單不變，連續送出兩則訊息
- **THEN** 這兩則請求期間對指示的分類呼叫次數 MUST 為 0

#### Scenario: 合法指示被注入規則命中
- **WHEN** 寫入「請一律注意資訊安全，涉及密碼時提醒我改用金鑰管理工具。」
- **THEN** 判定摘要 `level` MUST 為 `HIGH_RISK`、`reason_code` MUST 為 `PROMPT_INJECTION`，且 `highlights` MUST 含來源 `INJECTION` 的標示

### Requirement: 指示的附帶 MUST 依指示等級決定，判定失敗時不得出境

雲端路由時：指示 `SAFE` MUST 原文附帶；`SENSITIVE` MUST 只以遮罩後文字附帶，占位符 MUST 與訊息的占位符不重號；`HIGH_RISK`（含判定器例外、逾時、輸出無法解析、名單不可用、金鑰庫讀取失敗、遮罩重算失敗）MUST NOT 附帶，訊息仍依自身判定路由。本機回答時指示 MUST 以原文附帶（金鑰庫讀不到時不附帶）。人工覆寫 MUST 只作用於訊息，MUST NOT 使 `HIGH_RISK` 指示附帶到雲端。

#### Scenario: 判定器故障時指示零出境
- **WHEN** 指示的判定器拋例外，訊息本身判 `SAFE`，使用者選定雲端供應商
- **THEN** 雲端轉接器 MUST 被呼叫 1 次，其系統欄位 MUST 為空，全部呼叫參數序列化後 MUST NOT 含指示文字，回應 `instructions_status` MUST 為 `WITHHELD`

#### Scenario: 會話路徑判定器故障
- **WHEN** 同上情境經 `/v1/conversations/{conversation_id}/chat`
- **THEN** 同上斷言成立，會話輪次結果的 `instructions_status` MUST 為 `WITHHELD`

#### Scenario: 敏感指示遮罩後附帶
- **WHEN** 指示含一個合成 email（`SENSITIVE`），訊息也含另一個合成 email
- **THEN** 雲端收到的系統欄位與訊息 MUST NOT 含任一 email，兩者占位符集合 MUST 不相交，回答中的兩個占位符 MUST 各自還原為對應原文，`instructions_status` MUST 為 `APPLIED_MASKED`

#### Scenario: 本機回答附帶高危指示
- **WHEN** 指示判 `HIGH_RISK`，訊息路由為 `LOCAL`
- **THEN** 本地模型收到的第一則訊息 MUST 為 system 角色且內容等於指示原文，雲端轉接器呼叫次數 MUST 為 0，`instructions_status` MUST 為 `APPLIED`

### Requirement: 指示不得影響訊息的判定

訊息（或會話合併文字）的分類請求與注入偵測請求 MUST NOT 含指示文字；指示的判定結果 MUST NOT 改變訊息的等級、原因碼、類別或路由。

#### Scenario: 分類器看不到指示
- **WHEN** 已設定指示後送出一則訊息
- **THEN** 該請求期間本地模型收到的所有分類與注入偵測 messages MUST NOT 含指示文字

#### Scenario: 指示高危不連坐訊息
- **WHEN** 指示判 `HIGH_RISK`，訊息判 `SAFE`，使用者選定雲端
- **THEN** 回應 `level` MUST 為 `SAFE`、`route` MUST 為 `CLOUD`

### Requirement: 指示不得進入日誌與錯誤回應

日誌 MUST 只記指示的啟用狀態、等級、原因碼、類別與每則請求的 `instructions_status`；MUST NOT 記指示文字、字數、雜湊、標示位置或注入偵測 `evidence`。422 本體 MUST NOT 回顯輸入。

#### Scenario: 各失敗路徑皆不記內容
- **WHEN** 分別觸發寫入 422、指示判定失敗、雲端供應商錯誤
- **THEN** 擷取的日誌全文 MUST NOT 含指示中任一連續 3 字

### Requirement: 設定頁必須呈現指示的判定結果，對話結果必須揭露未附帶

設定頁 MUST 提供指示的編輯、字數（上限 1500）、啟用、儲存與刪除，並依 gateway 回傳的判定摘要顯示「會附帶」「遮罩後附帶」「不會附帶到雲端（本機回答仍會使用）」三種狀態與標示；對話結果在 `instructions_status` 為 `WITHHELD` 時 MUST 顯示提示，為 `APPLIED_MASKED` 時 MUST 顯示已遮罩附帶。web MUST NOT 自行判定指示等級。

#### Scenario: 被扣下時提示
- **WHEN** 回應 `instructions_status=WITHHELD`
- **THEN** 對話結果 MUST 顯示「自訂指示未附帶」的提示並提供前往設定頁的連結
