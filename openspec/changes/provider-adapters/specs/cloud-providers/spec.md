## ADDED Requirements

### Requirement: 支援多家雲端供應商與本地模型對話

gateway MUST 支援 OpenAI、Gemini、Anthropic 三家雲端供應商與本地 Ollama 的對話，並 MUST 從各供應商的列出模型端點取得可選模型，MUST NOT 內建寫死的雲端模型 ID。

#### Scenario: 列出可選模型
- **WHEN** 使用者已設定 `anthropic` 金鑰並請求其模型清單
- **THEN** gateway MUST 回傳該供應商列出模型端點提供的模型 ID

### Requirement: 供應商錯誤不得洩漏金鑰且未設金鑰不得出境

未設定金鑰時 MUST 回可辨識錯誤且 MUST NOT 發出任何對外請求；供應商回傳錯誤時，回給使用者的錯誤訊息 MUST NOT 含金鑰。

#### Scenario: 未設定金鑰
- **WHEN** 使用者選擇 `gemini` 但未設定其金鑰
- **THEN** 回應 MUST 為可辨識的「未設定金鑰」錯誤，對外請求次數 MUST 為 0
