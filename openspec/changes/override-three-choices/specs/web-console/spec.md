# 網頁主控台規格 delta（override-three-choices）

## ADDED Requirements

### Requirement: 標示濃淡偏好鍵

前端 MAY 在 localStorage 以鍵 `hybrid-agent.highlight-alpha` 保存會話標示的濃淡偏好；這是本卡唯一登記的介面偏好鍵。值 MUST 為 4～30 的整數字串（百分比）；讀到越界、非整數或無法解析的值時 MUST 回預設 10。此鍵 MUST NOT 含對話內容、回答、標記、規則文字或金鑰。儲存不可用（讀寫拋例外）時 MUST NOT 崩潰，濃淡 MUST 只在本分頁生效。

#### Scenario: 不合法的值回預設
- **WHEN** localStorage 中 `hybrid-agent.highlight-alpha` 為 `3`、`31` 或 `abc`
- **THEN** 讀出的濃淡 MUST 為 10

#### Scenario: 儲存不可用時不崩潰
- **WHEN** localStorage 的讀寫皆拋例外，使用者在設定頁把濃淡調到 20
- **THEN** 介面 MUST NOT 崩潰，本分頁的標示濃淡 MUST 為 20%，重新讀取偏好 MUST 回預設 10
