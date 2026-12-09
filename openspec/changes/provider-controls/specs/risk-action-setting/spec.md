# 高危處置設定規格 delta v0.1（provider-controls；以 settings-risk-action v0.2 同名 ADDED 為底，須在其後歸檔）

## MODIFIED Requirements

### Requirement: 設定讀取失敗或值不合法時必須以拒絕生效

只有在資料根可用、設定目錄存在且本次啟動已通過目錄權限檢查、而設定檔不存在時，生效值才可為預設 `LOCAL`（來源 `DEFAULT`）。資料根不可用、設定目錄不在、啟動時未完成讀檔，或設定檔存在但無法讀取、不是合法 UTF-8 JSON、鍵集合不等於 `{"version","value"}`、`version` 不為 1、`value` 不為 `LOCAL` 或 `BLOCK`（大小寫敏感）或檔案超過 1 KiB 時，生效值 MUST 為 `BLOCK`、來源 `FALLBACK`。上述情況下 `/v1/chat` 與會話路徑 MUST 照常回應（`route=BLOCK`），MUST NOT 失敗為 500；例外：雲端目標且 provider-controls 不可用時（資料根不可用、設定目錄不在或啟動時未完成讀檔，控制設定必同時不可用），MUST 依 egress-routing 回 503 `PROVIDER_CONTROLS_UNAVAILABLE`、不產生 `route`，雲端轉接器呼叫次數 MUST 為 0。設定值 MUST 在啟動時讀入，MUST NOT 於首次請求時才惰性讀取。取值點回傳列舉外的值時 MUST 改回 `BLOCK`，MUST NOT 讓請求失敗為 500。任何設定值與來源下，判定器故障且未附有效人工覆寫時雲端轉接器呼叫次數 MUST 為 0。

#### Scenario: 設定檔損毀
- **WHEN** 設定檔內容為 `{"version":1,"value":"ALLOW"}`，使用者以雲端目標送出高危內容
- **THEN** 控制設定可用且目標未停用時，回應 `route` MUST 為 `BLOCK`；不論何者，雲端轉接器呼叫次數 MUST 為 0，`GET /v1/settings` MUST 回來源 `FALLBACK`

#### Scenario: 已存拒絕後資料根不可用
- **WHEN** 使用者曾把高危處置存為 `BLOCK`，之後 gateway 啟動時資料根或設定目錄無法存取
- **THEN** 生效值 MUST 為 `BLOCK`、來源 `FALLBACK`，MUST NOT 為 `LOCAL`／`DEFAULT`；provider-controls 同時不可用，雲端目標請求 MUST 回 503 `PROVIDER_CONTROLS_UNAVAILABLE`、雲端轉接器呼叫次數 MUST 為 0；本地目標請求照常本地回答

#### Scenario: 判定器故障
- **WHEN** 生效值為 `LOCAL` 或 `BLOCK`，本地分類器逾時，請求經 `/v1/chat` 或會話路徑
- **THEN** 雲端轉接器呼叫次數 MUST 為 0
