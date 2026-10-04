## ADDED Requirements

### Requirement: 本地模型層的等級與類別互相矛盾時必須視為高危

本地模型層回傳等級 `SAFE`、但命中類別含 `NONE` 以外任何值時，最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `MODEL_INCONSISTENT`；本檢查 MUST 先於「模型層判 SAFE 時依規則層片段數定為 SENSITIVE 或 SAFE」執行。

#### Scenario: 模型層判 SAFE 但類別為合約
- **WHEN** 本地模型層回傳等級 `SAFE`、類別 `["CONTRACT"]`
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `MODEL_INCONSISTENT`

#### Scenario: 模型層判 SAFE 且類別為空
- **WHEN** 本地模型層回傳等級 `SAFE`、類別為空陣列，注入偵測器回 `injection` 為 false，規則層片段數為 0
- **THEN** 最終等級 MUST 為 `SAFE`

### Requirement: 本地模型層等級只有 SAFE 與 HIGH_RISK

本地模型層的輸出 schema 中等級列舉 MUST 恰為 `SAFE` 與 `HIGH_RISK`，類別列舉 MUST NOT 含 `CREDENTIAL`（憑證類只由規則層產生）；模型層回傳任何其他值（含 `SENSITIVE`）時，最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_INVALID_OUTPUT`。`SENSITIVE` MUST 只由規則層片段與合併表產生。

#### Scenario: 模型層回傳 SENSITIVE
- **WHEN** 本地模型層回傳等級 `SENSITIVE`
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_INVALID_OUTPUT`

### Requirement: 遮乾淨的請求應能遮罩後送雲端，且殘留個資不得遮罩出境

評估集中原標 `SENSITIVE` 的樣本（個資已全被規則層遮罩），判為 `SENSITIVE` 的比例 MUST 不低於 80%；同時評估集中「遮罩後殘留個資」類樣本判為 `SAFE` 或 `SENSITIVE` 的筆數 MUST 為 0。兩條門檻 MUST 成對生效，MUST NOT 以放寬「遮罩後模型層判非 SAFE 即 HIGH_RISK」的規則或放寬提示詞換取前者。

#### Scenario: 遮罩後送雲端率不足
- **WHEN** 執行 `make gate-eval`，原標 `SENSITIVE` 樣本判為 `SENSITIVE` 的比例低於 80%
- **THEN** 輸出 MUST 含該讀數並判 FAIL

#### Scenario: 殘留個資被判為可遮罩出境
- **WHEN** 執行 `make gate-eval`，任一「遮罩後殘留個資」樣本判為 `SENSITIVE` 或 `SAFE`
- **THEN** 輸出 MUST 列出該筆數並判 FAIL
