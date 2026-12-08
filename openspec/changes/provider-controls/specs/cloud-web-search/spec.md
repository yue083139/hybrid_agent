## MODIFIED Requirements

### Requirement: 三家生成請求帶搜尋工具

當既有風險路由允許出境（SAFE 或 SENSITIVE）且 provider-controls 的連網搜尋開關為開時，gateway SHALL 經 egress.dispatch 對所選 OpenAI、Gemini 或 Claude 的生成請求附上該家官方搜尋工具；開關為關或控制設定不可用時，生成請求 MUST NOT 帶任何搜尋工具、搜尋專用欄位或 OpenAI 固定網頁來源附句，`sources` MUST 為空陣列。開關值與供應商啟停 MUST 取自同一次 dispatch 的同一份控制快照。模型清單與連線測試 MUST NOT 附工具。HIGH_RISK 與判定故障 MUST 維持零雲端呼叫。本需求取代 additional-cloud-providers「固定錯誤與文字輸出」中的「拒絕工具」，僅限本卡所列搜尋工具。

#### Scenario: SAFE 與 SENSITIVE 帶工具
- **WHEN** 連網搜尋開，SAFE 或 SENSITIVE 訊息選任一家雲端模型
- **THEN** 生成請求含該家搜尋工具欄位；SENSITIVE 本體只含 masked 文字

#### Scenario: 搜尋關不帶工具
- **WHEN** 連網搜尋關，SAFE 或 SENSITIVE 訊息選任一家雲端模型
- **THEN** 生成請求不含 `tools`、`include`、`tool_choice`，OpenAI `input` 不含固定附句，回應 `sources` 為空陣列

#### Scenario: 判定故障零出境
- **WHEN** 分類 exception、timeout、輸出無法解析或判為 HIGH_RISK（不論搜尋開關）
- **THEN** 三家雲端 GET 與 POST 呼叫次數為零
