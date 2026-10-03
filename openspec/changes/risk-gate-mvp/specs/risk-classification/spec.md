## ADDED Requirements

### Requirement: 每則請求必須產出風險等級與命中類別

gateway MUST 對每則使用者請求產出風險等級（`SAFE`、`SENSITIVE`、`HIGH_RISK` 三者之一）、命中類別集合、規則層片段位置與原因碼；多層判定的結果 MUST 取最高等級，任何一層 MUST NOT 降低另一層的判定。

#### Scenario: 含台灣身分證與手機的請求
- **WHEN** 請求文字含 `A123456789` 與 `0912-345-678`，且本地模型層未判出合約或公司機密
- **THEN** 等級 MUST 為 `SENSITIVE`，類別含 `PII`，片段位置 MUST 涵蓋兩段原文

#### Scenario: 含 API 金鑰形狀的請求
- **WHEN** 請求文字含 `AKIA` 開頭、主體 16 字元的存取金鑰形狀
- **THEN** 等級 MUST 為 `HIGH_RISK`，類別含 `CREDENTIAL`，且 MUST NOT 呼叫本地模型層

### Requirement: SENSITIVE 只在有可遮罩片段時成立

當本地模型層判出 `CONTRACT` 或 `COMPANY_CONFIDENTIAL` 且等級不低於 `SENSITIVE`，或判出 `PII` 但規則層片段數為 0 時，最終等級 MUST 為 `HIGH_RISK`。

#### Scenario: 模型層判出合約內容
- **WHEN** 本地模型層回傳等級 `SENSITIVE`、類別含 `CONTRACT`
- **THEN** 最終等級 MUST 為 `HIGH_RISK`

#### Scenario: 模型層判出個資但規則層找不到片段
- **WHEN** 本地模型層回傳類別 `PII`、等級 `SENSITIVE`，規則層片段數為 0
- **THEN** 最終等級 MUST 為 `HIGH_RISK`，原因碼 MUST 為 `PII_UNLOCATED`

### Requirement: 判定器故障時預設不出境

本地模型層發生例外、逾時、非 2xx 回應、輸出無法解析或值不在列舉內時，最終等級 MUST 為 `HIGH_RISK`，原因碼 MUST 可辨識為判定器故障；MUST NOT 有任何程式路徑在判定器故障時產出 `SAFE` 或 `SENSITIVE`。

#### Scenario: 本地模型逾時
- **WHEN** Ollama 在逾時門檻內未回應
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_UNAVAILABLE`

#### Scenario: 本地模型回傳列舉外的等級
- **WHEN** Ollama 回傳的 JSON 中等級為 `LOW`
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_INVALID_OUTPUT`

### Requirement: 超長輸入不得繞過判定

原文超過單塊上限時 MUST 切塊逐塊判定並取最高等級；超過總長上限時 MUST 直接判為 `HIGH_RISK`。

#### Scenario: 機密藏在第一塊之後
- **WHEN** 請求長 10000 字，前 6000 字為一般文字、其後含憑證形狀字串
- **THEN** 最終等級 MUST 為 `HIGH_RISK`

#### Scenario: 超過總長上限
- **WHEN** 請求長 30000 字
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `INPUT_TOO_LONG`
