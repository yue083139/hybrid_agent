# 高危處置設定規格 delta v0.2（settings-risk-action）

## ADDED Requirements

### Requirement: 高危處置的生效值必須有唯一且明確的來源

高危處置只能為 `LOCAL` 或 `BLOCK`，語意為「最終等級 `HIGH_RISK` 且目標為雲端模型時」改由本機模型回答或拒絕；目標為本地模型時 MUST 一律本地回答，不受此設定影響。生效值 MUST 依序取自：環境變數（含 `.env` 與建構參數，有設即鎖定，來源 `ENV`）、執行期設定檔（來源 `RUNTIME`）、預設 `LOCAL`（來源 `DEFAULT`）。`/v1/classify`、`/v1/chat` 與會話路徑 MUST 經同一取值點取得生效值，每請求只取一次。

#### Scenario: 環境變數鎖定
- **WHEN** 環境變數設為 `BLOCK`，設定檔內為 `LOCAL`
- **THEN** `GET /v1/settings` MUST 回 `high_risk_action=BLOCK`、`high_risk_action_source=ENV`；`PATCH /v1/settings` MUST 回 409 `SETTING_LOCKED` 且設定檔不變

#### Scenario: 無環境變數也無設定檔
- **WHEN** gateway 首次啟動
- **THEN** 生效值 MUST 為 `LOCAL`、來源 `DEFAULT`

### Requirement: 設定讀取失敗或值不合法時必須以拒絕生效

只有在資料根可用、設定目錄存在且本次啟動已通過目錄權限檢查、而設定檔不存在時，生效值才可為預設 `LOCAL`（來源 `DEFAULT`）。資料根不可用、通過目錄權限檢查後設定目錄仍不在（競態）、啟動時未完成讀檔，或設定檔存在但無法讀取、不是合法 UTF-8 JSON、鍵集合不等於 `{"version","value"}`、`version` 不為 1、`value` 不為 `LOCAL` 或 `BLOCK`（大小寫敏感）或檔案超過 1 KiB 時，生效值 MUST 為 `BLOCK`、來源 `FALLBACK`。上述情況下 `/v1/chat` 與會話路徑 MUST 照常回應（`route=BLOCK`），MUST NOT 失敗為 500。設定值 MUST 在啟動時讀入，MUST NOT 於首次請求時才惰性讀取。取值點回傳列舉外的值時 MUST 改回 `BLOCK`，MUST NOT 讓請求失敗為 500。任何設定值與來源下，判定器故障且未附有效人工覆寫時雲端轉接器呼叫次數 MUST 為 0。

#### Scenario: 設定檔損毀
- **WHEN** 設定檔內容為 `{"version":1,"value":"ALLOW"}`，使用者以雲端目標送出高危內容
- **THEN** 回應 `route` MUST 為 `BLOCK`，雲端轉接器呼叫次數 MUST 為 0，`GET /v1/settings` MUST 回來源 `FALLBACK`

#### Scenario: 已存拒絕後資料根不可用
- **WHEN** 使用者曾把高危處置存為 `BLOCK`，之後 gateway 啟動時資料根或設定目錄無法存取
- **THEN** 生效值 MUST 為 `BLOCK`、來源 `FALLBACK`，MUST NOT 為 `LOCAL`／`DEFAULT`；高危雲端目標請求 MUST 回 200 且 `route=BLOCK`

#### Scenario: 判定器故障
- **WHEN** 生效值為 `LOCAL` 或 `BLOCK`，本地分類器逾時，請求經 `/v1/chat` 或會話路徑
- **THEN** 雲端轉接器呼叫次數 MUST 為 0

### Requirement: 高危處置只能由本機同源 JSON 請求寫入並耐久保存

`PATCH /v1/settings` MUST 只接受通過既有來源守衛（迴路來源、Host 白名單、Origin 白名單）、只有一個 `Content-Type` 標頭且其媒體型別為 `application/json`（容許參數）的請求，本體 MUST 只含 `high_risk_action`。gateway MUST 在設定檔以原子置換寫入並同步到磁碟後才更新生效值並回 200；資料根不可用（含另一個 gateway 程序持有生命週期鎖）或寫入任一步失敗 MUST 回 503 `SETTINGS_UNAVAILABLE`，生效值與原檔 MUST 不變。寫入後重啟 gateway，生效值 MUST 等於寫入值。

#### Scenario: 寫入後重啟
- **WHEN** 無環境變數，`PATCH /v1/settings` 本體為 `{"high_risk_action":"BLOCK"}` 回 200，之後以同一資料根重啟
- **THEN** `GET /v1/settings` MUST 回 `BLOCK`、來源 `RUNTIME`

#### Scenario: 跨站或非 JSON 寫入
- **WHEN** 請求帶外來 Host、外來 Origin、來自非迴路位址，或 `Content-Type` 為 `text/plain`
- **THEN** 回應 MUST 非 2xx，生效值與設定檔 MUST 不變

### Requirement: 改值必須留不含內容的稽核紀錄

每次寫入成功、被鎖定拒絕、寫入失敗與讀檔落 `BLOCK` MUST 各記一行日誌，欄位只含設定名、舊值、新值、來源或固定原因碼；MUST NOT 含請求本體、設定檔內容、檔案路徑、例外訊息或來源位址。

#### Scenario: 改值稽核
- **WHEN** 使用者把高危處置由 `LOCAL` 改為 `BLOCK`
- **THEN** 日誌 MUST 恰有一行 `setting=high_risk_action old=LOCAL new=BLOCK source=RUNTIME`，且不含資料根路徑
