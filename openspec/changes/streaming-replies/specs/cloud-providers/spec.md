# OpenAI 規格 delta v0.1（streaming-replies）

## MODIFIED Requirements

### Requirement: 第一階段OpenAI文字對話

gateway MUST 支援OpenAI與既有Ollama；雲端文字MUST只經egress.dispatch或egress.dispatch_stream的同一分類與遮罩鏈，原 /v1/chat 只有當則 message 出境，Responses請求MUST store=false；非串流端點MUST stream=false，只有 streaming-replies 的串流端點 MAY stream=true，其餘請求參數 MUST 與非串流相同。Gemini／Claude 已由 additional-cloud-providers 補齊；搜尋附句與工具依 cloud-web-search，原 /v1/chat 的原文或遮罩內容只來自當則 message，不帶歷史。經批准的會話入口 SHALL 使用本機歷史，依 persistent-conversations 每次逐則及整體重新判定、保留最高風險與完整遮罩；任何判定或投影失敗雲端零呼叫。

#### Scenario: 遮罩後送雲端

- **WHEN** 分類為SENSITIVE且OpenAI已設金鑰
- **THEN** 上游收到masked、回應在本機還原占位符，route=CLOUD_MASKED

#### Scenario: 分類器故障

- **WHEN** 任一判定環節故障
- **THEN** 高危LOCAL或BLOCK，OpenAI呼叫零次

#### Scenario: 串流與非串流送出相同內容

- **WHEN** 同一則 SENSITIVE 訊息分別經 `/v1/chat` 與 `/v1/chat/stream` 送 OpenAI
- **THEN** 兩次上游收到的 input、instructions、model 與其餘參數 MUST 相同，只有 stream 不同
