# 出境路由規格 delta v0.1（custom-instructions）

## ADDED Requirements

### Requirement: 自訂指示只能經出境咽喉以供應商系統欄位附帶

自訂指示 MUST 只經 `egress.dispatch()` 傳給雲端轉接器，並 MUST 以供應商原生系統欄位附帶（OpenAI `instructions`、Anthropic `system`、Gemini `system_instruction`），MUST NOT 拼入使用者內容欄；本機回答 MUST 以 `role=system` 訊息附帶。未附帶時三家轉接器 MUST NOT 帶該欄位。最終等級為 `HIGH_RISK` 的請求 MUST 仍不呼叫任何雲端轉接器，不因指示而改變。

#### Scenario: 系統欄位對應
- **WHEN** 指示判 `SAFE`，訊息判 `SAFE`，分別選定 `openai`、`anthropic`、`gemini`
- **THEN** 假轉接器 MUST 各自在 `instructions`、`system`、`system_instruction` 收到指示原文，使用者內容欄 MUST 等於訊息原文

#### Scenario: 未附帶時呼叫不變
- **WHEN** 未設定指示
- **THEN** 三家轉接器的呼叫參數 MUST 與本卡實作前的快照相同

#### Scenario: 高危訊息仍零出境
- **WHEN** 指示判 `SAFE`，訊息最終等級為 `HIGH_RISK`
- **THEN** 雲端轉接器的呼叫次數 MUST 為 0
