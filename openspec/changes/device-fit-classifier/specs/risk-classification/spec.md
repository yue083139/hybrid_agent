## ADDED Requirements

### Requirement: 分類上下文與塊長的可證上界

分類與注入偵測請求的 `num_ctx` MUST 由單一常數提供（8192），疑似截斷的守門線 MUST 由同一常數推導（常數減 1024）；單塊長度 MUST 使「每碼位 4 token 的最壞編碼＋分類提示詞開銷」小於守門線（1500 碼位：1500×4＋565＝6565＜7168）。超過單塊上限時切塊（步距 1300、相鄰重疊 200）逐塊判定取最高等級的既有要求不變。

#### Scenario: 最壞編碼的單塊不觸發截斷
- **WHEN** 單塊為 1500 個 4 位元組碼位，分類請求以 `num_ctx` 8192 送出
- **THEN** Ollama 回報的 `prompt_eval_count` MUST 小於 7168，該塊 MUST 被完整讀入判定

#### Scenario: 守門線跟隨常數
- **WHEN** 模型回報 `prompt_eval_count` 為 7168
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_TRUNCATED`

#### Scenario: 機密位於塊邊界
- **WHEN** 請求長 3000 碼位，合約條款全文位於第 1300～1500 碼位之間（跨第一塊結尾與第二塊開頭）
- **THEN** 至少一塊 MUST 完整包含該條款，最終等級 MUST 為 `HIGH_RISK`

### Requirement: 分類模型閒置卸載

分類、偵測、預載與本機回答請求的 `keep_alive` MUST 為 `"10m"`，MUST NOT 為 `-1`。模型卸載後下一則請求重新載入；重新載入失敗或逾時 MUST 沿用判定器故障的既有處置（`HIGH_RISK`），未附有效覆寫時 MUST NOT 出境。

#### Scenario: 卸載後重新載入失敗
- **WHEN** 模型已卸載，下一則分類請求於重新載入時逾時
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_UNAVAILABLE`，雲端轉接器呼叫次數 MUST 為 0

### Requirement: 本機回答的上下文長度

本機回答在「系統指示＋訊息」合計不超過 3000 碼位時 `num_ctx` MUST 為 8192（與分類相同，不觸發重載）；超過時 MUST 為 16384。

#### Scenario: 短本機回答不重載
- **WHEN** 本機回答的系統指示與訊息合計 2999 碼位
- **THEN** 送往 Ollama 的 `num_ctx` MUST 為 8192

#### Scenario: 長本機回答改用大上下文
- **WHEN** 本機回答的系統指示與訊息合計 3001 碼位
- **THEN** 送往 Ollama 的 `num_ctx` MUST 為 16384
