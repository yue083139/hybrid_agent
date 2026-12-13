## ADDED Requirements

### Requirement: 探索其他本機模型

本機模型選單旁 MUST 提供開啟 Ollama 模型庫的連結；連結網址 MUST 為介面寫死的常數，MUST 在新分頁開啟且不送 Referer。

#### Scenario: 開啟模型庫
- **WHEN** 使用者在會話頁或臨時對話按「探索其他模型」
- **THEN** 系統 MUST 以新分頁開啟 `https://ollama.com/search`，原分頁 MUST 保留
