## ADDED Requirements

### Requirement: 回答語言固定句

gateway MUST 依偏好回答語言列舉，在決定回答（雲端或本機）時以系統提示附帶寫死的固定句，排在自訂指示之前；列舉為 NONE 時 MUST NOT 附帶。`egress.dispatch()` MUST 只收列舉並在內部查常數，MUST NOT 收句子字串。固定句 MUST NOT 進入風險判定、注入偵測或分類請求，MUST NOT 改變出境判定：判定器故障時路由照現行規則（雲端目標依高危處置；本地目標一律本機回答），雲端轉接器 MUST 零呼叫；改由本機回答時固定句照常附帶；路由為 BLOCK 時 MUST 零呼叫。

#### Scenario: 雲端回答附帶繁中句
- **WHEN** 偏好為 ZH_HANT 且訊息判定 SAFE、目標為雲端
- **THEN** 轉接器收到的系統提示 MUST 以繁中固定句開頭

#### Scenario: 判定器故障且處置為 BLOCK
- **WHEN** 偏好為 EN、目標為雲端、高危處置為 BLOCK，判定器故障且未附覆寫
- **THEN** 雲端轉接器與本機回答 MUST 皆為零次呼叫

#### Scenario: 判定器故障改由本機回答
- **WHEN** 偏好為 EN、目標為雲端、高危處置為 LOCAL，判定器故障且未附覆寫
- **THEN** 雲端轉接器 MUST 零次呼叫，本機回答的 system 角色 MUST 為英文固定句

#### Scenario: 設定檔不合法
- **WHEN** 設定檔內容不是合法列舉
- **THEN** 生效值 MUST 為 NONE、來源 MUST 為 FALLBACK，且 MUST NOT 附帶任何固定句

## MODIFIED Requirements

### Requirement: 自訂指示只能經出境咽喉以供應商系統欄位附帶

自訂指示 MUST 只經 `egress.dispatch()` 傳給雲端轉接器，並 MUST 以供應商原生系統欄位附帶（OpenAI `instructions`、Anthropic `system`、Gemini `system_instruction`），MUST NOT 拼入使用者內容欄；本機回答 MUST 以 `role=system` 訊息附帶。未附帶指示且偏好回答語言為 `NONE` 時三家轉接器 MUST NOT 帶該欄位；偏好回答語言非 `NONE` 時該欄位 MUST 以回答語言固定句開頭（answer-language）。最終等級為 `HIGH_RISK` 的請求 MUST 仍不呼叫任何雲端轉接器，不因指示而改變。

#### Scenario: 系統欄位對應
- **WHEN** 指示判 `SAFE`，訊息判 `SAFE`，分別選定 `openai`、`anthropic`、`gemini`
- **THEN** 假轉接器 MUST 各自在 `instructions`、`system`、`system_instruction` 收到指示原文，使用者內容欄 MUST 等於訊息原文

#### Scenario: 未附帶時呼叫不變
- **WHEN** 未設定指示且偏好回答語言為 `NONE`
- **THEN** 三家轉接器的呼叫參數 MUST 與本卡實作前的快照相同

#### Scenario: 高危訊息仍零出境
- **WHEN** 指示判 `SAFE`，訊息最終等級為 `HIGH_RISK`
- **THEN** 雲端轉接器的呼叫次數 MUST 為 0
