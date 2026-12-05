# 出境路由規格 delta v0.2

## MODIFIED Requirements

### Requirement: 路由必須依最終風險等級與使用者選擇決定

`SAFE` MUST 路由至使用者選定的雲端供應商並送原文；`SENSITIVE` MUST 只送遮罩後文字；`HIGH_RISK` MUST 依設定路由至本地模型回答或拒絕，MUST NOT 呼叫任何雲端轉接器；使用者選定本地模型時 MUST 一律本地回答、不呼叫雲端轉接器；本地模型不可用而設定為本地回答時 MUST 改為拒絕並附可辨識原因碼。經 human-exposure-review 有效人工覆寫的請求，最終等級 MUST 已重算為 `SAFE` 或 `SENSITIVE`，並依上述規則路由；規則層辨識到的憑證片段與紅色片段 MUST 一律遮罩。

#### Scenario: 高危請求不出境
- **WHEN** 最終等級為 `HIGH_RISK`
- **THEN** 雲端轉接器的呼叫次數 MUST 為 0，回應的路由欄位 MUST 為 `LOCAL` 或 `BLOCK`

#### Scenario: 判定器故障時不出境
- **WHEN** 本地模型層拋出例外，且請求未附有效人工覆寫
- **THEN** 雲端轉接器的呼叫次數 MUST 為 0

#### Scenario: 被降級的雲端請求
- **WHEN** 使用者選定 `anthropic`，最終等級為 `HIGH_RISK`、設定為本地回答
- **THEN** 回應 `route` MUST 為 `LOCAL`，`requested_provider` MUST 為 `anthropic`

#### Scenario: 人工覆寫後出境
- **WHEN** 原判 `HIGH_RISK`（`MODEL_FLAGGED`），請求附有效人工覆寫，原文含一個 email
- **THEN** 雲端轉接器 MUST 被呼叫一次且收到的文字 MUST NOT 含該 email，回應 `route` MUST 為 `CLOUD_MASKED`、`reason_code` MUST 為 `USER_OVERRIDE`
