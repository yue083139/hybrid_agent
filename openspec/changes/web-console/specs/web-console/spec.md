## ADDED Requirements

### Requirement: 每則訊息必須顯示風險等級、命中類別與實際路由

對話介面 MUST 對每則使用者訊息顯示 gateway 回傳的風險等級、命中類別與實際路由；介面 MUST NOT 自行判定風險。

#### Scenario: 被降級的高危訊息
- **WHEN** gateway 回傳等級 `HIGH_RISK`、類別 `CONTRACT`、路由 `LOCAL`、`requested_provider` 為 `openai`
- **THEN** 該訊息 MUST 顯示「高危」「合約」「降級」「本地回答」字樣

#### Scenario: 使用者選擇本地模型
- **WHEN** 使用者選定 `ollama`，gateway 回傳路由 `LOCAL`、`requested_provider` 為 `ollama`
- **THEN** 該訊息 MUST 顯示「本地模型」，MUST NOT 顯示「降級」

### Requirement: 金鑰輸入送出後不得留存於介面

設定頁送出金鑰後 MUST 清空輸入框，頁面 MUST 只顯示是否已設定與末四碼，DOM MUST NOT 含金鑰全文。

#### Scenario: 送出金鑰
- **WHEN** 使用者輸入金鑰並送出成功
- **THEN** 輸入框值 MUST 為空，頁面 MUST 顯示末四碼且 MUST NOT 含金鑰全文
