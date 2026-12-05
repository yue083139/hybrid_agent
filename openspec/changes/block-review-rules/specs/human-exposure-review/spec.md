# 人工審閱出境 v0.3

## Purpose

讓使用者看見系統為何攔下或遮罩一則訊息，並能以逐則標記與人工覆寫自行決定怎麼出境；系統負責提醒與提供本地算力，最終出境權在使用者。

## ADDED Requirements

### Requirement: 判定結果必須回傳紅黃標示

`/v1/classify`、`/v1/chat` 回應與會話輪次結果 MUST 含 `highlights` 陣列，每項含碼位範圍（左閉右開）、`kind`（`BLOCK`、`MASK` 或 `ALLOW`）與 `source`。`kind` 為 `BLOCK` 的項目 MUST 涵蓋規則層憑證片段、語意規則錨點、注入特徵命中、`deny` 命中與使用者紅標；本地分類器判高危時 MUST 標出該塊在原文中的範圍；會話高危來自歷史輪次時 MUST 含一筆 `source` 為 `HISTORY` 的整則項目。`kind` 為 `MASK` 的項目 MUST 與實際送出時被遮罩的片段一致。標示 MUST 只含位置，MUST NOT 含原文；位置無法定位時 MUST 以整則為範圍。會話路徑的標示 MUST 以當則原文碼位表示。

#### Scenario: 語意規則命中
- **WHEN** 請求含「這份合約的付款條款為每月 30 萬元」
- **THEN** 最終等級 MUST 為 `HIGH_RISK`，`highlights` MUST 含 `kind` 為 `BLOCK`、`source` 為 `SEMANTIC` 且範圍落在原文「合約」的項目

#### Scenario: 遮罩片段標黃
- **WHEN** 請求含 email，最終等級為 `SENSITIVE`
- **THEN** `highlights` MUST 含覆蓋該 email 的 `MASK` 項目

#### Scenario: 會話中遮罩片段的位置
- **WHEN** 會話第二輪當則含 email，歷史含其他文字，最終等級為 `SENSITIVE`
- **THEN** 該輪 `highlights` 的 `MASK` 項目 MUST 恰為當則原文中該 email 的碼位範圍

### Requirement: 逐則標記

請求 MAY 附 `marks` 陣列，每項含碼位範圍與 `action`（`MASK`、`BLOCK`、`ALLOW`），作用於當則訊息。`BLOCK` 標記 MUST 等同 `deny` 名單命中；`MASK` 標記 MUST 等同 `mask` 名單命中；`ALLOW` 標記 MUST 等同 `allow` 名單命中，且 MUST NOT 使憑證或紅色片段放行。逐則標記與名單衝突時，紅色（不論來源）MUST 最優先，其餘情況逐則標記 MUST 優先於名單。標記範圍越界、`start` 不小於 `end` 或彼此重疊時 MUST 回 422，且雲端轉接器呼叫次數 MUST 為 0。

#### Scenario: 使用者標紅
- **WHEN** 使用者把「下季報價」標為 `BLOCK` 後送出，目標為雲端
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `USER_BLOCK`，雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 使用者把系統紅標改為放行
- **WHEN** 上一次因「內部」語意命中而被擋，使用者把該片段標為 `ALLOW` 後重送，其餘文字判安全
- **THEN** 最終等級 MUST 為 `SAFE` 或 `SENSITIVE`，請求 MUST 經雲端轉接器送出

#### Scenario: 標記越界
- **WHEN** `marks` 中某項的 `end` 大於訊息碼位數
- **THEN** MUST 回 422，雲端轉接器呼叫次數 MUST 為 0

### Requirement: 人工覆寫

請求 MAY 附 `override`，內含 `content_sha256`、使用者確認過的 `acknowledged_reason` 與 `acknowledged_categories`，類別含 `CREDENTIAL` 時另含 `credential_phrase`。gateway MUST 先照常判定；會話路徑 MUST 以合併各列與整體後的結果核對。判定為 `HIGH_RISK` 且 `override` 有效時，MUST 只以確定性層重算遮罩：遮罩集合為憑證、規則層片段、黃色與紅色片段，扣掉放行片段（憑證與紅色不可扣）。最終等級 MUST 為 `SENSITIVE`（有遮罩片段）或 `SAFE`（無遮罩片段），原因碼 MUST 為 `USER_OVERRIDE`，類別 MUST 保留原判定。重算過程發生任何例外時 MUST 維持 `HIGH_RISK`，雲端轉接器呼叫次數 MUST 為 0。判定不為 `HIGH_RISK` 時 `override` MUST 被忽略。

#### Scenario: 判定器故障後人工覆寫
- **WHEN** 本地分類器逾時，請求附有效 `override`，`acknowledged_reason` 為 `CLASSIFIER_UNAVAILABLE`、類別為空
- **THEN** 雲端轉接器 MUST 被呼叫一次，回應原因碼 MUST 為 `USER_OVERRIDE`、路由 MUST 為 `CLOUD` 或 `CLOUD_MASKED`

#### Scenario: 覆寫時紅色仍遮罩
- **WHEN** 名單 `deny` 含「鳳凰計畫」，請求含「鳳凰計畫」並附有效 `override`
- **THEN** 雲端轉接器收到的文字 MUST NOT 含「鳳凰計畫」，回應原因碼 MUST 為 `USER_OVERRIDE`

#### Scenario: 覆寫憑證並附確認詞
- **WHEN** 請求含 `sk-` 後接 40 個 `0`，或含一段完整的合成 PEM 私鑰（含標頭、本體與結尾標記），附有效 `override` 與正確確認詞
- **THEN** 送往雲端的文字 MUST NOT 含該金鑰字串，也 MUST NOT 含私鑰本體的任何一行

#### Scenario: 覆寫重算拋出例外
- **WHEN** 有效覆寫的確定性重算拋出例外
- **THEN** 最終等級 MUST 為 `HIGH_RISK`，雲端轉接器呼叫次數 MUST 為 0

### Requirement: 人工覆寫的有效條件

`override` 有效 MUST 同時滿足：目標為雲端供應商；伺服器以當則訊息與 `marks` 重算的 SHA-256 等於 `content_sha256`；重新判定的原因碼等於 `acknowledged_reason`；類別為 `acknowledged_categories` 的子集；類別含 `CREDENTIAL` 時 `credential_phrase` 恰為「我確認送出憑證」。目標為本地模型時 MUST 回 422；雜湊、原因碼或類別不符時 MUST 回 409 `OVERRIDE_STALE`；缺確認詞或確認詞不符時 MUST 回 422 `OVERRIDE_CONFIRMATION_REQUIRED`。以上拒絕情形的雲端轉接器呼叫次數 MUST 為 0。

#### Scenario: 覆寫時內容已改變
- **WHEN** 使用者確認的類別為 `[]`，重新判定得到類別 `["CONTRACT"]`
- **THEN** MUST 回 409 `OVERRIDE_STALE`，雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 覆寫挪用到別則訊息
- **WHEN** 判定器停機，對訊息 A 確認的 `override` 隨訊息 B 送出，兩者原因碼與類別相同
- **THEN** MUST 回 409 `OVERRIDE_STALE`，雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 覆寫憑證缺確認詞
- **WHEN** 請求含 API 金鑰形狀，附 `override` 但未附 `credential_phrase`
- **THEN** MUST 回 422 `OVERRIDE_CONFIRMATION_REQUIRED`，雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 覆寫目標為本地模型
- **WHEN** 請求附 `override`，`target.provider` 為 `ollama`
- **THEN** MUST 回 422，雲端轉接器呼叫次數 MUST 為 0

### Requirement: 覆寫確認畫面必須揭露不會套用的保護

前端的覆寫確認畫面 MUST 列出原因與類別。原因為 `RULES_UNAVAILABLE` 時 MUST 明示「名單無法讀取，這次不會套用你的遮罩與不出境名單」；類別含 `CREDENTIAL` 時 MUST 要求逐字輸入確認詞，並明示「系統只能遮住它認得的憑證格式」；紅色範圍為整則時 MUST 明示「整則將以遮罩送出」；會話中有先前未出境的輪次時 MUST 明示「先前未出境的 N 輪不會一起送出」。覆寫重送 MUST 使用新的 `request_id`。

#### Scenario: 名單無法讀取時覆寫
- **WHEN** 回應原因碼為 `RULES_UNAVAILABLE`，使用者按「仍要送出」
- **THEN** 確認畫面 MUST 含「這次不會套用你的遮罩與不出境名單」，確認後送出的 `override.acknowledged_reason` MUST 為 `RULES_UNAVAILABLE`

### Requirement: 覆寫必須留稽核紀錄

每次有效覆寫 MUST 寫一行日誌，內容 MUST 只含請求 id、`override=true`、原原因碼、類別與最終路由，MUST NOT 含原文、標記片段文字、內容雜湊或確認詞。

#### Scenario: 覆寫日誌不含原文
- **WHEN** 含「鳳凰計畫」的請求經有效覆寫送出
- **THEN** 日誌 MUST 含 `override=true` 與原原因碼，MUST NOT 含「鳳凰計畫」

#### Scenario: 供應商失敗仍留稽核
- **WHEN** 有效覆寫的請求已交給雲端轉接器，供應商回錯（502 `PROVIDER_ERROR`）
- **THEN** 日誌 MUST 仍含該次 `override=true` 與原原因碼；稽核行 MUST 在出境前寫出，不得依賴出境成功
