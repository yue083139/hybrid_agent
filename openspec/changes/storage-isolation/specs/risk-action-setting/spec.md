## ADDED Requirements

### Requirement: 啟動檢查的設定組與金鑰會話組必須各自失敗

gateway 啟動時 MUST 把資料儲存檢查分為三組：資料根組（生命週期鎖與資料根目錄）、設定組（設定目錄）、金鑰會話組（金鑰庫目錄、會話備份目錄、金鑰庫遷移未完成標記）。資料根組失敗時三組 MUST 皆視為不可用。設定組失敗 MUST NOT 使金鑰庫或會話不可用；金鑰會話組失敗 MUST NOT 使設定被視為不可用，設定生效值 MUST 仍取自設定檔。設定的三個寫入端點（高危處置、雲端供應商控制、裝置配適）MUST 只在本次啟動通過設定目錄檢查時寫入，否則 MUST 回 503 且不寫檔。任何組合下，判定器故障且未附有效人工覆寫時雲端轉接器呼叫次數 MUST 為 0。

#### Scenario: 金鑰庫遷移未完成
- **WHEN** 資料根有 `vault.db.migration-incomplete`，設定檔存 `LOCAL`
- **THEN** `GET /v1/settings` MUST 回 `LOCAL`、來源 `RUNTIME`；`GET /v1/keys` MUST 回 503；設定寫入 MUST 回 200；雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 設定目錄不可用
- **WHEN** 設定目錄未通過權限檢查，金鑰庫與資料根正常
- **THEN** 高危處置 MUST 為 `BLOCK`、來源 `FALLBACK`；設定寫入 MUST 回 503；`GET /v1/keys` MUST 回 200；建立會話 MUST 回 201

#### Scenario: 另一個 gateway 程序持鎖
- **WHEN** 生命週期鎖被另一程序持有
- **THEN** 設定 MUST 為 `BLOCK`／`FALLBACK`、設定寫入 MUST 回 503、金鑰庫與會話 MUST 不可用

### Requirement: 高危處置只能以單一取值點流入判定

`classify` 的處置參數與 `prepare_context` 的處置參數 MUST 只接受取值點 `risk_action.current()` 的回傳值；例外 MUST 綁定檔案與形狀：指示判定寫死 `BLOCK`、`prepare_context` 原樣轉交自己的參數。以其他方式取得的值（含 `getattr`、`model_dump`、寫死值、引數展開、改名匯入）流入時，架構測試 MUST 判紅。

#### Scenario: 寫死放寬值
- **WHEN** 任一模組以 `classify(text, client, "LOCAL")` 呼叫
- **THEN** 架構測試 MUST 失敗
