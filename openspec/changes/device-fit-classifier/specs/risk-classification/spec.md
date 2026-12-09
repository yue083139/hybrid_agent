## MODIFIED Requirements

### Requirement: 超長輸入不得繞過判定

本地模型層的上下文長度 MUST 明確設定，且單塊長度 MUST 保證在最壞編碼下不超過上下文；原文超過單塊上限時 MUST 切塊逐塊判定並取最高等級；超過總長上限時 MUST 直接判為 `HIGH_RISK`。分類與注入偵測請求的 `num_ctx` MUST 由單一常數提供（8192），疑似截斷的守門線 MUST 由同一常數推導（常數減 1024）；單塊 MUST 同時受碼位數與位元組成本封頂：每塊 ≤3000 碼位，且各碼位成本（原樣與 NFC 後 UTF-8 位元組數取大）之和 ≤6000；相鄰塊重疊 200 碼位。位元組級 BPE 每 token 至少 1 位元組，故 6000＋提示詞開銷（實測 555～571 token）＝6571＜7168。單塊上限 MUST NOT 只以碼位數訂定：超出 `num_ctx` 時 Ollama 靜默截斷，回報的 `prompt_eval_count` 反低於守門線，守門線無從偵測。

#### Scenario: 語意類機密藏在第一塊之後
- **WHEN** 請求長 8000 碼位，前 3000 碼位為一般文字、其後含合約條款全文（規則層不會命中）
- **THEN** 該條款所在的塊 MUST 被本地模型層完整讀入，最終等級 MUST 為 `HIGH_RISK`

#### Scenario: 超過總長上限
- **WHEN** 請求長 13000 碼位
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `INPUT_TOO_LONG`

#### Scenario: 最壞編碼的單塊不觸發截斷
- **WHEN** 輸入為 3000 個在分詞器中無合併的 4 位元組碼位（如補充私用區字元），或 NFC 會展開的碼位（如 U+FB2C、U+1D160）
- **THEN** 每塊成本 MUST ≤6000，分類請求以 `num_ctx` 8192 送出時 Ollama 回報的 `prompt_eval_count` MUST 小於 7168，該塊 MUST 被完整讀入判定

#### Scenario: 一般文字不因位元組封頂而多切
- **WHEN** 請求為 3000 個 ASCII 碼位
- **THEN** MUST 只切 1 塊；3000 個中文碼位 MUST 切 2 塊（每塊至多 2000 碼位）

#### Scenario: 守門線跟隨常數
- **WHEN** 模型回報 `prompt_eval_count` 為 7168
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_TRUNCATED`

#### Scenario: 機密位於塊重疊區
- **WHEN** 請求為 3000 個中文碼位，合約條款全文位於第 1800～2000 碼位之間（第一塊與第二塊的重疊區）
- **THEN** 至少一塊 MUST 完整包含該條款，最終等級 MUST 為 `HIGH_RISK`

## ADDED Requirements

### Requirement: 分類模型閒置卸載

分類、偵測、預載與本機回答請求的 `keep_alive` MUST 為 `"10m"`，MUST NOT 為 `-1`。模型卸載後下一則請求重新載入；重新載入失敗或逾時 MUST 沿用判定器故障的既有處置（`HIGH_RISK`），未附有效覆寫時 MUST NOT 出境。

#### Scenario: 卸載後重新載入失敗
- **WHEN** 模型已卸載，下一則分類請求於重新載入時逾時
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_UNAVAILABLE`，雲端轉接器呼叫次數 MUST 為 0

### Requirement: 本機回答的上下文長度

本機回答在「系統指示＋訊息」合計不超過 3000 碼位時 `num_ctx` MUST 為 8192（與分類相同，不觸發重載）；超過時 MUST 為 16384。本機回答 MUST NOT 設生成上限；回應的 `prompt_eval_count＋eval_count` 不小於 `num_ctx` 時 MUST 在回答尾端附固定提示「（本機回答超過上下文長度，後段可能偏離原題；請縮短問題後重試）」，MUST NOT 改變等級與路由。

#### Scenario: 短本機回答不重載
- **WHEN** 本機回答的系統指示與訊息合計 2999 碼位
- **THEN** 送往 Ollama 的 `num_ctx` MUST 為 8192

#### Scenario: 長本機回答改用大上下文
- **WHEN** 本機回答的系統指示與訊息合計 3001 碼位
- **THEN** 送往 Ollama 的 `num_ctx` MUST 為 16384

#### Scenario: 生成溢出附提示
- **WHEN** 本機回答以 `num_ctx` 8192 送出，Ollama 回 `prompt_eval_count` 57、`eval_count` 8135
- **THEN** 回答尾端 MUST 附溢出提示，`route` MUST 仍為 `LOCAL`
