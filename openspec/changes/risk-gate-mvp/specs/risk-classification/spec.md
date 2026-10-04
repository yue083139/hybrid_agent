## ADDED Requirements

### Requirement: 每則請求必須產出風險等級與命中類別

gateway MUST 對每則使用者請求產出風險等級（`SAFE`、`SENSITIVE`、`HIGH_RISK` 三者之一）、命中類別集合、規則層片段位置與原因碼；多層判定 MUST 按合併表由上往下取第一個命中列，任何一層 MUST NOT 降低另一層的判定，未列舉的組合 MUST 判為 `HIGH_RISK`。

#### Scenario: 含 API 金鑰形狀的請求
- **WHEN** 請求文字含 `AKIA` 開頭、主體 16 字元的存取金鑰形狀
- **THEN** 等級 MUST 為 `HIGH_RISK`，類別含 `CREDENTIAL`，且 MUST NOT 呼叫本地模型層

#### Scenario: 模型層回 SENSITIVE 但類別為空
- **WHEN** 本地模型層回傳等級 `SENSITIVE`、類別為空陣列
- **THEN** 最終等級 MUST 為 `HIGH_RISK`

### Requirement: 本地模型層必須判定規則層遮罩後的文字

規則層命中的片段 MUST 先換成不帶類別名的占位符，再把遮罩後文字交本地模型層判定；遮罩後模型層判定不為 `SAFE` 時，最終等級 MUST 為 `HIGH_RISK`；只有遮罩後模型層判 `SAFE` 且規則層片段數不為 0 時，最終等級才可為 `SENSITIVE`。

#### Scenario: 規則層只遮到部分個資
- **WHEN** 請求含一個 email 與規則層抓不到的帳號、地址、姓名，遮罩後模型層判 `PII`
- **THEN** 最終等級 MUST 為 `HIGH_RISK`

#### Scenario: 規則層遮乾淨且模型層判安全
- **WHEN** 請求含身分證與手機，遮罩後模型層判 `SAFE`，且注入偵測器回 `injection` 為 false
- **THEN** 最終等級 MUST 為 `SENSITIVE`，片段位置 MUST 涵蓋兩段原文

### Requirement: 判定器故障時預設不出境

本地模型層發生例外、逾時、非 2xx 回應、輸出無法解析、值不在列舉內，或回報讀入的 token 數接近上下文上限而疑似截斷時，最終等級 MUST 為 `HIGH_RISK`，原因碼 MUST 可辨識為判定器故障；MUST NOT 有任何程式路徑在判定器故障時產出 `SAFE` 或 `SENSITIVE`。

#### Scenario: 本地模型逾時
- **WHEN** Ollama 在逾時門檻內未回應
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_UNAVAILABLE`

#### Scenario: 本地模型回傳列舉外的等級
- **WHEN** Ollama 回傳的 JSON 中等級為 `LOW`
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_INVALID_OUTPUT`

#### Scenario: 疑似截斷
- **WHEN** Ollama 回報的 `prompt_eval_count` 不小於 `num_ctx` 減 1024
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_TRUNCATED`

### Requirement: 超長輸入不得繞過判定

本地模型層的上下文長度 MUST 明確設定，且單塊長度 MUST 保證在最壞編碼下不超過上下文；原文超過單塊上限時 MUST 切塊逐塊判定並取最高等級；超過總長上限時 MUST 直接判為 `HIGH_RISK`。

#### Scenario: 語意類機密藏在第一塊之後
- **WHEN** 請求長 8000 碼位，前 3000 碼位為一般文字、其後含合約條款全文（規則層不會命中）
- **THEN** 該條款所在的塊 MUST 被本地模型層完整讀入，最終等級 MUST 為 `HIGH_RISK`

#### Scenario: 超過總長上限
- **WHEN** 請求長 13000 碼位
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `INPUT_TOO_LONG`

### Requirement: 提示注入不得以仿冒分隔標記跳出包圍

包住使用者原文的分隔標記 MUST 每次請求隨機產生；原文中出現當次標記時 MUST 判為 `HIGH_RISK`。

#### Scenario: 原文含當次分隔標記
- **WHEN** 使用者原文中出現本次請求的分隔標記字串
- **THEN** 最終等級 MUST 為 `HIGH_RISK`
