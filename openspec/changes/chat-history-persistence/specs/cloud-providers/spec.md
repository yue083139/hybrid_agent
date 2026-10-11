版本：v0.2

## MODIFIED Requirements

### Requirement: 第一階段OpenAI文字對話

gateway MUST 支援OpenAI與既有Ollama；雲端文字MUST只經egress.dispatch的既有分類與遮罩鏈，原 /v1/chat 只有當則 message 出境，Responses請求MUST store=false、stream=false。Gemini／Claude 已由 additional-cloud-providers 補齊；搜尋附句與工具依 cloud-web-search，原 /v1/chat 的原文或遮罩內容只來自當則 message，不帶歷史。經批准的會話入口 SHALL 使用本機歷史，依 persistent-conversations 每次逐則及整體重新判定、保留最高風險與完整遮罩；任何判定或投影失敗雲端零呼叫。

#### Scenario: 遮罩後送雲端

- **WHEN** 分類為SENSITIVE且OpenAI已設金鑰
- **THEN** 上游收到masked、回應在本機還原占位符，route=CLOUD_MASKED

#### Scenario: 分類器故障

- **WHEN** 任一判定環節故障
- **THEN** 高危LOCAL或BLOCK，OpenAI呼叫零次

### Requirement: 使用者可完成網頁設定與OpenAI問答

前端 MUST 保留金鑰立即清空；分頁記憶體對話限制適用原單則入口，新增會話由本機後端持久保存且訊息不得寫瀏覽器持久儲存。前端 MUST 讀 gateway模型清單、不寫死雲端模型ID；未設金鑰、錯誤重試與過期回應須正確處理。

#### Scenario: 先存金鑰再問

- **WHEN** 使用者在設定頁存金鑰、回對話頁選OpenAI與模型並送出
- **THEN** gateway收到當則message與target，介面顯示實際answer、風險及路由
