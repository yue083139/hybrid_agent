## ADDED Requirements

### Requirement: 本機可用模型清單

gateway SHALL 提供 `GET /v1/local-models`，回傳本機 Ollama 已安裝且同時符合下列四條的模型：Ollama 雲端功能已停用；模型為本機 GGUF（無 `remote_host`、`remote_model`，`model_info` 非空）；`capabilities` 含 `completion`；名稱符合 `^[A-Za-z0-9._:-]{1,128}$`。雲端功能未停用或 Ollama 不可用時 MUST 回 503 `LOCAL_MODELS_UNAVAILABLE` 且不回任何部分清單。列清單 MUST NOT 載入任何模型。清單 MUST NOT 作為放行依據：送出時對本機模型的逐則檢查照舊。

#### Scenario: 遠端與非對話模型被排除
- **WHEN** Ollama 已安裝的模型含一個遠端別名、一個只有 embedding 能力的模型、一個名稱帶斜線的模型與 `qwen3:4b`
- **THEN** 清單 MUST 只含 `qwen3:4b`

#### Scenario: 雲端功能未停用
- **WHEN** Ollama `/api/status` 回報雲端功能未停用
- **THEN** 端點 MUST 回 503 `LOCAL_MODELS_UNAVAILABLE`，且 MUST NOT 呼叫 `/api/tags`

#### Scenario: 清單外的遠端模型仍被擋
- **WHEN** 使用者以不在清單內的遠端模型 ID 送出本機目標訊息
- **THEN** 本機 Ollama 的 `/api/chat` MUST NOT 被呼叫，該則路由 MUST 為 `BLOCK`
