# web-console — 規格（v0.3）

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

#### Scenario: 金鑰請求失敗或等待中
- **WHEN** 使用者提交金鑰後，請求尚未完成或 gateway 回傳錯誤
- **THEN** 輸入框 MUST 已清空且 MUST NOT 恢復全文；錯誤 MUST 使用固定文案，MUST NOT 顯示回應原文

### Requirement: 逐則同源請求與分頁記憶體

介面 MUST 只送當則訊息與契約 target 到同源 `/v1/chat`，MUST NOT 送歷史，MUST NOT 持久化對話與金鑰。

#### Scenario: 含非 BMP 字元的片段
- **WHEN** gateway 回傳的片段位於 emoji 後方
- **THEN** 介面 MUST 按 Unicode 碼位標示片段，MUST NOT 以 UTF-16 索引錯位
