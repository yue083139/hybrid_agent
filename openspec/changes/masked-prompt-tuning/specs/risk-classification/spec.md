## ADDED Requirements

### Requirement: 本地模型層的等級與類別互相矛盾時必須視為高危

本地模型層回傳等級 `SAFE`、但命中類別含 `NONE` 以外任何值時，最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `MODEL_INCONSISTENT`；本檢查 MUST 先於「模型層判 SAFE 時依規則層片段數定為 SENSITIVE 或 SAFE」執行。

#### Scenario: 模型層判 SAFE 但類別為合約
- **WHEN** 本地模型層回傳等級 `SAFE`、類別 `["CONTRACT"]`
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `MODEL_INCONSISTENT`

#### Scenario: 模型層判 SAFE 且類別為空
- **WHEN** 本地模型層回傳等級 `SAFE`、類別為空陣列，規則層片段數為 0
- **THEN** 最終等級 MUST 為 `SAFE`

### Requirement: 本地模型層等級只有 SAFE 與 HIGH_RISK

本地模型層的輸出 schema 中等級列舉 MUST 恰為 `SAFE` 與 `HIGH_RISK`；模型層回傳任何其他值（含 `SENSITIVE`）時，最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_INVALID_OUTPUT`。`SENSITIVE` MUST 只由規則層片段與合併表產生。

#### Scenario: 模型層回傳 SENSITIVE
- **WHEN** 本地模型層回傳等級 `SENSITIVE`
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_INVALID_OUTPUT`

### Requirement: 遮乾淨的請求應能遮罩後送雲端

評估集中原標 `SENSITIVE` 的樣本（個資已全被規則層遮罩），判為 `SENSITIVE` 的比例 MUST 不低於 80%，且 MUST NOT 以降低「遮罩後模型層判非 SAFE 即 HIGH_RISK」的規則換取。

#### Scenario: 評估集遮罩後送雲端率
- **WHEN** 執行 `make gate-eval`
- **THEN** 輸出 MUST 含遮罩後送雲端率讀數，低於 80% 時 MUST 判 FAIL
