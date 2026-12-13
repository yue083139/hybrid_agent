## ADDED Requirements

### Requirement: 回答語言固定句

gateway MUST 依偏好回答語言列舉，在決定回答（雲端或本機）時以系統提示附帶寫死的固定句，排在自訂指示之前；列舉為 NONE 時 MUST NOT 附帶。固定句 MUST NOT 進入風險判定、注入偵測或分類請求，MUST NOT 改變出境判定：判定器故障且無有效覆寫或路由為 BLOCK 時 MUST 零呼叫。

#### Scenario: 雲端回答附帶繁中句
- **WHEN** 偏好為 ZH_HANT 且訊息判定 SAFE、目標為雲端
- **THEN** 轉接器收到的系統提示 MUST 以繁中固定句開頭

#### Scenario: 判定器故障
- **WHEN** 偏好為 EN 且判定器故障、未附覆寫
- **THEN** 雲端轉接器與本機回答 MUST 皆為零次呼叫

#### Scenario: 設定檔不合法
- **WHEN** 設定檔內容不是合法列舉
- **THEN** 生效值 MUST 為 NONE、來源 MUST 為 FALLBACK，且 MUST NOT 附帶任何固定句
