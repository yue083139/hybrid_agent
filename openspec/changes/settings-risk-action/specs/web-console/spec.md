# 網頁主控台規格 delta v0.2（settings-risk-action）

## ADDED Requirements

### Requirement: 設定頁可修改高危處置

設定頁 SHALL 以二選一（改由本機模型回答／拒絕）顯示並修改高危處置，按儲存才送 `PATCH /v1/settings`，畫面 MUST 以伺服器回應為準、不樂觀更新。來源為 `ENV` 時選項 MUST 停用並說明由環境變數鎖定；來源為 `FALLBACK` 時 MUST 以警示說明暫以拒絕處理、重新儲存可修復。分類模型 MUST 維持唯讀。設定值 MUST NOT 存入 localStorage／IndexedDB。

#### Scenario: 環境變數鎖定
- **WHEN** `GET /v1/settings` 回來源 `ENV`
- **THEN** 兩個選項與儲存鈕 MUST 停用，畫面 MUST 顯示環境變數名 `HYBRID_HIGH_RISK_ACTION`

#### Scenario: 儲存失敗
- **WHEN** `PATCH /v1/settings` 回 503
- **THEN** 畫面 MUST 顯示錯誤，選取狀態 MUST 回到伺服器原值
