# OpenAI 雲端接線規格

## Purpose

定義已交付的 OpenAI 文字對話、模型清單、連線測試與前端接線；Gemini／Claude 依 additional-cloud-providers，搜尋例外依 cloud-web-search。

## Requirements

### Requirement: 第一階段OpenAI文字對話

gateway MUST 支援OpenAI與既有Ollama；雲端文字MUST只經egress.dispatch的既有分類與遮罩鏈，原 /v1/chat 只有當則 message 出境，Responses請求MUST store=false、stream=false。Gemini／Claude 已由 additional-cloud-providers 補齊；搜尋附句與工具依 cloud-web-search，原 /v1/chat 的原文或遮罩內容只來自當則 message，不帶歷史。經批准的會話入口 SHALL 使用本機歷史，依 persistent-conversations 每次逐則及整體重新判定、保留最高風險與完整遮罩；任何判定或投影失敗雲端零呼叫。

#### Scenario: 遮罩後送雲端

- **WHEN** 分類為SENSITIVE且OpenAI已設金鑰
- **THEN** 上游收到masked、回應在本機還原占位符，route=CLOUD_MASKED

#### Scenario: 分類器故障

- **WHEN** 任一判定環節故障
- **THEN** 高危LOCAL或BLOCK，OpenAI呼叫零次

### Requirement: metadata不攜帶使用者內容

系統 SHALL 提供已批准的模型清單GET與連線測試POST；只從既有加密庫取金鑰，MUST經egress metadata入口，MUST NOT收明文金鑰或使用者訊息。

#### Scenario: 取得模型清單

- **WHEN** 已設OpenAI金鑰並請求/v1/providers/openai/models
- **THEN** 回provider與models[{id}]，上游只GET /models

#### Scenario: 測試連線

- **WHEN** 請求/v1/providers/openai/test
- **THEN** 用模型清單驗證憑證可用，成功回provider與connected=true，不發對話或計為回答配額成功

### Requirement: 上游錯誤與金鑰不回顯

缺金鑰MUST回409且零對外；金鑰庫失敗MUST回503；上游錯誤／逾時／空白／不完整MUST回502固定code，MUST NOT轉傳原文、錯誤本體或金鑰。SDK日誌MUST不含使用者原文與金鑰。

#### Scenario: 上游401夾帶金鑰

- **WHEN** 上游錯誤訊息包含金鑰
- **THEN** 只回PROVIDER_ERROR，瀏覽器與日誌不含金鑰全文

### Requirement: 使用者可完成網頁設定與OpenAI問答

前端 MUST 保留金鑰立即清空；分頁記憶體對話限制適用原單則入口，新增會話由本機後端持久保存且訊息不得寫瀏覽器持久儲存。前端 MUST 讀 gateway模型清單、不寫死雲端模型ID；未設金鑰、錯誤重試與過期回應須正確處理。

#### Scenario: 先存金鑰再問

- **WHEN** 使用者在設定頁存金鑰、回對話頁選OpenAI與模型並送出
- **THEN** gateway收到當則message與target，介面顯示實際answer、風險及路由
