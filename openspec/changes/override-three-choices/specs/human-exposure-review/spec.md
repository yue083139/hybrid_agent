# 人工審閱出境 delta v0.3（override-three-choices）

## MODIFIED Requirements

### Requirement: 人工覆寫

請求 MAY 附 `override`，內含 `mode`（`RAW` 或 `MASK_ALL`）、`content_sha256`、使用者確認過的 `acknowledged_reason` 與 `acknowledged_categories`，類別含 `CREDENTIAL` 時另含 `credential_phrase`。gateway MUST 先照常判定；會話路徑 MUST 以合併各列與整體後的結果核對。判定為 `HIGH_RISK` 且 `override` 有效時，MUST 只以確定性資料與本次判定已得的標示重算遮罩，MUST NOT 再呼叫本地分類器或注入偵測器：`mode` 為 `RAW` 時遮罩集合 MUST 恰為規則層憑證片段；`mode` 為 `MASK_ALL` 時遮罩集合 MUST 為本次判定全部 `kind=BLOCK` 標示（`HISTORY` 除外）、黃色、規則層個資與憑證片段的聯集，放行 MUST NOT 扣除其中任何 `BLOCK` 範圍與憑證。最終等級 MUST 為 `SENSITIVE`（有遮罩片段）或 `SAFE`（無遮罩片段），原因碼 MUST 為 `USER_OVERRIDE`，類別 MUST 保留原判定。判定前處理本身失敗或重算過程發生任何例外時 MUST 維持 `HIGH_RISK`，雲端轉接器呼叫次數 MUST 為 0。判定不為 `HIGH_RISK` 時 `override` MUST 被忽略。

#### Scenario: 判定器故障後以原文照送覆寫
- **WHEN** 本地分類器逾時，請求含一個 email，附有效 `override`（`mode=RAW`、`acknowledged_reason=CLASSIFIER_UNAVAILABLE`、類別為空）
- **THEN** 雲端轉接器 MUST 被呼叫一次，收到的文字 MUST 含該 email，回應原因碼 MUST 為 `USER_OVERRIDE`

#### Scenario: 原文照送只遮憑證
- **WHEN** 請求同時含 `sk-` 後接 40 個 `0`、deny 名單字「鳳凰計畫」、使用者標紅「下季報價」與「合約」語意錨點，附有效 `override`（`mode=RAW`）與正確確認詞
- **THEN** 雲端轉接器收到的文字 MUST NOT 含該金鑰字串，MUST 含「鳳凰計畫」「下季報價」「合約」原文

#### Scenario: 自動替換遮住模型判定的範圍
- **WHEN** 本地分類器判一則短訊息 `HIGH_RISK`（`MODEL_FLAGGED`），請求附有效 `override`（`mode=MASK_ALL`）
- **THEN** 雲端轉接器收到的文字 MUST 只含占位符、MUST NOT 含該訊息的任何原文；本地分類器在此請求中的呼叫次數 MUST 等於未覆寫時的判定次數

#### Scenario: 自動替換遮住模型未判完的後段
- **WHEN** 一則超過 6000 字的訊息，本地分類器判首塊 `HIGH_RISK`，第三塊另含合成高危字，請求附有效 `override`（`mode=MASK_ALL`）
- **THEN** 雲端轉接器收到的文字 MUST NOT 含第三塊的高危字

#### Scenario: 自動替換遮住語意、注入與名單標示
- **WHEN** 請求的 `BLOCK` 標示分別來自語意規則、規則層注入特徵、deny 名單與使用者標紅，附有效 `override`（`mode=MASK_ALL`）
- **THEN** 雲端轉接器收到的文字 MUST NOT 含任一 `BLOCK` 標示範圍內的原文

#### Scenario: 覆寫憑證並附確認詞
- **WHEN** 請求含一段完整的合成 PEM 私鑰（含標頭、本體與結尾標記），附有效 `override`（任一 `mode`）與正確確認詞
- **THEN** 送往雲端的文字 MUST NOT 含私鑰本體的任何一行

#### Scenario: 覆寫重算拋出例外
- **WHEN** 有效覆寫（任一 `mode`）的確定性重算拋出例外
- **THEN** 最終等級 MUST 為 `HIGH_RISK`，雲端轉接器呼叫次數 MUST 為 0

### Requirement: 人工覆寫的有效條件

`override` 有效 MUST 同時滿足：含 `mode` 且為 `RAW` 或 `MASK_ALL`；目標為雲端供應商；伺服器以當則訊息與 `marks` 重算的 SHA-256 等於 `content_sha256`；重新判定的原因碼等於 `acknowledged_reason`；類別為 `acknowledged_categories` 的子集；類別含 `CREDENTIAL` 時 `credential_phrase` 恰為「我確認送出憑證」。缺 `mode` 或 `mode` 不在列舉內時 MUST 回 422；目標為本地模型時 MUST 回 422；雜湊、原因碼或類別不符時 MUST 回 409 `OVERRIDE_STALE`；缺確認詞或確認詞不符時 MUST 回 422 `OVERRIDE_CONFIRMATION_REQUIRED`。以上拒絕情形的雲端轉接器呼叫次數 MUST 為 0。

#### Scenario: 覆寫缺 mode
- **WHEN** 判定器停機，請求附雜湊、原因與類別皆正確但不含 `mode` 的 `override`
- **THEN** MUST 回 422，雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 覆寫時內容已改變
- **WHEN** 使用者確認的類別為 `[]`，重新判定得到類別 `["CONTRACT"]`
- **THEN** MUST 回 409 `OVERRIDE_STALE`，雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 覆寫挪用到別則訊息
- **WHEN** 判定器停機，對訊息 A 確認的 `override` 隨訊息 B 送出，兩者原因碼與類別相同
- **THEN** MUST 回 409 `OVERRIDE_STALE`，雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 覆寫憑證缺確認詞
- **WHEN** 請求含 API 金鑰形狀，附 `override`（任一 `mode`）但未附 `credential_phrase`
- **THEN** MUST 回 422 `OVERRIDE_CONFIRMATION_REQUIRED`，雲端轉接器呼叫次數 MUST 為 0

### Requirement: 覆寫確認畫面必須揭露不會套用的保護

前端被擋時 MUST 提供「自動替換為占位符後送出」（主按鈕）、「本機處理」、「原文照送（憑證仍遮罩）」三個處置與「依標記重新送出」。「原文照送」MUST 先開頁內確認對話框，列出原因、類別與會以原文送出的標示來源及數量（`UNJUDGED` MUST 計入並稱「模型未判定」）；回應含 `source=HISTORY` 標示時 MUST 明示「先前輪次的高危內容也會以原文送出」。原因為 `RULES_UNAVAILABLE` 時 MUST 明示「名單無法讀取，這次不會套用你的遮罩與黑名單」；類別含 `CREDENTIAL` 時 MUST 要求逐字輸入確認詞，並明示「系統只能遮住它認得的憑證格式」；`MASK_ALL` 會使整則成為占位符時 MUST 明示「整則將以占位符送出」；本地模型未完成判定其餘文字時 MUST 明示「未標示的部分以原文送出」；會話中有先前未出境的輪次時 MUST 明示「先前未出境的 N 輪不會一起送出」。覆寫與本機處理的重送 MUST 使用新的 `request_id`。「本機處理」MUST 以 `target.provider=ollama`、`target.model` 為 `/v1/settings` 的 `classifier_model` 重送且不附 `override`；回應已為本地回答或原因碼為 `LOCAL_UNAVAILABLE` 時該按鈕 MUST 停用。

#### Scenario: 原文照送的對話框
- **WHEN** 回應含 `SEMANTIC` 與 `DENY_LIST` 標示，使用者按「原文照送（憑證仍遮罩）」
- **THEN** 對話框 MUST 列出兩種來源與各自數量並說明以原文送出，確認後送出的 `override.mode` MUST 為 `RAW`

#### Scenario: 本地模型無法回答
- **WHEN** 回應原因碼為 `LOCAL_UNAVAILABLE`
- **THEN** 「本機處理」按鈕 MUST 停用

### Requirement: 覆寫必須留稽核紀錄

每次有效覆寫 MUST 在出境前寫一行日誌，內容 MUST 只含請求 id、`override=true`、`mode`、原原因碼、類別與最終路由，MUST NOT 含原文、標記片段文字、內容雜湊或確認詞。本機處理不是覆寫，MUST NOT 寫覆寫行。

#### Scenario: 覆寫日誌記 mode 不記原文
- **WHEN** 含「鳳凰計畫」的請求以 `mode=RAW` 經有效覆寫送出
- **THEN** 日誌 MUST 含 `override=true`、`mode=RAW` 與原原因碼，MUST NOT 含「鳳凰計畫」

#### Scenario: 供應商失敗仍留稽核
- **WHEN** 有效覆寫的請求已交給雲端轉接器，供應商回錯（502 `PROVIDER_ERROR`）
- **THEN** 日誌 MUST 仍含該次 `override=true` 與 `mode`；稽核行 MUST 在出境前寫出

## ADDED Requirements

### Requirement: 憑證標示來源

規則層憑證片段的 `BLOCK` 標示 `source` MUST 為 `CREDENTIAL`；規則層個資的標示 `source` MUST 仍為 `RULE`。gateway 讀出舊會話輪次時，`source=RULE` 且 `kind=BLOCK` 的標示 MUST 在回應中對應為 `CREDENTIAL`；前端 MUST NOT 自行推斷憑證。

#### Scenario: 金鑰與 email 並存
- **WHEN** 請求同時含 `sk-` 後接 40 個 `0` 與一個 email
- **THEN** 金鑰範圍的標示 `source` MUST 為 `CREDENTIAL`，email 範圍的標示 `source` MUST 為 `RULE`

#### Scenario: 舊輪次的憑證標示
- **WHEN** 讀出一個 #36 時期保存、含 `source=RULE`、`kind=BLOCK` 標示的會話輪次
- **THEN** 回應中該標示的 `source` MUST 為 `CREDENTIAL`

### Requirement: 模型未判完的範圍必須標示

本地分類器逐塊判定時，若某塊拿到有效判定並提早返回（判高危、不一致或偵測到注入），其後各塊 MUST 以 `kind=BLOCK`、`source=UNJUDGED` 標示；若某塊沒有拿到有效判定（例外與非例外的返回皆是，含逾時、輸出無效、偵測器無回應、偵測器輸出無效、標記撞名），自該塊起至結尾 MUST 以 `UNJUDGED` 標示。逐塊判定未開始（確定性層已定案）時 MUST NOT 產生 `UNJUDGED`。`UNJUDGED` MUST NOT 改變等級與原因碼。

#### Scenario: 首塊判高危
- **WHEN** 一則 6514 字的訊息，首塊被判 `HIGH_RISK`，位置 6007 另有合成高危字
- **THEN** 回應 MUST 含涵蓋位置 6007 的 `UNJUDGED` 標示，分類器呼叫次數 MUST 為 1

#### Scenario: 單塊輸出無效
- **WHEN** 一則短訊息，本地分類器回傳無法解析的輸出（`CLASSIFIER_INVALID_OUTPUT`），請求附有效 `override`（`mode=MASK_ALL`）
- **THEN** 判定結果 MUST 含涵蓋整則的 `UNJUDGED` 標示，雲端轉接器收到的文字 MUST NOT 含該訊息任何原文

#### Scenario: 憑證短路不標未判定
- **WHEN** 請求含 `sk-` 後接 40 個 `0`
- **THEN** 回應 MUST NOT 含 `UNJUDGED` 標示

### Requirement: 標示以淡色與線型呈現

前端 MUST 以淡底色加線型呈現標示：`BLOCK` 紅色實線、`MASK` 黃色點線、`ALLOW` 綠色虛線。底色濃淡預設 10%，MUST 可在設定頁於 4%～30% 間調整，以 localStorage 只存一個整數；讀到非法值 MUST 回 10%，儲存不可用時 MUST 只在本分頁生效。任一濃淡下標示文字與疊色後背景的對比 MUST ≥ 4.5:1。紅色的說明文字 MUST NOT 寫「不出境」。

#### Scenario: 濃淡偏好越界
- **WHEN** localStorage 中的濃淡值為 31
- **THEN** 介面 MUST 以 10% 呈現

#### Scenario: 最淡時仍可讀
- **WHEN** 濃淡設為 4%
- **THEN** 三種標示的文字對比 MUST ≥ 4.5:1，且三者 MUST 可由線型區分

### Requirement: 標示卡片的開啟與可及性

指標停留約 300ms MUST 顯示標示卡片，點擊 MUST 固定；鍵盤 MUST 能以 Tab 逐一走訪標示、Enter 開啟、Esc 關閉並還原焦點；粗指標裝置 MUST 改以點擊開啟底部抽屜；卡片內按鈕觸控目標 MUST ≥ 44×44px。卡片 MUST 顯示詞、目前顏色與 `highlight.source` 對應的來源名稱，MUST NOT 由前端自行判定來源。

#### Scenario: 鍵盤走訪
- **WHEN** 一則訊息有紅、黃、綠各一個標示，使用者連按 Tab
- **THEN** 焦點 MUST 依序落在三個標示上，Enter 開啟卡片、Esc 關閉後焦點 MUST 回到該標示

### Requirement: 卡片內改色與存成規則

卡片內改色 MUST 以當則 `marks` 表達；「存成規則」MUST 預設紅→`deny`、黃→`mask`、綠→`allow` 並經 `POST /v1/rules`。`source=CREDENTIAL` 的標示 MUST 停用改綠與存成 `allow`。

#### Scenario: 憑證不可存成白名單
- **WHEN** 使用者開啟 `source=CREDENTIAL` 標示的卡片
- **THEN** 「改綠」與「存成白名單」MUST 為停用

#### Scenario: 存成規則跟顏色
- **WHEN** 使用者在黃色標示的卡片按「存成規則」且未改選名單
- **THEN** 前端 MUST 送出 `POST /v1/rules`，本體 `list` 為 `mask`

### Requirement: 歷史輪次的標示

歷史輪次 MUST 同樣顯示標示並可開啟卡片；歷史輪改色 MUST 經已完成輪次標記端點保存，卡片 MUST 明示「只影響之後送出的上下文，已送出的內容不會收回」。

#### Scenario: 歷史輪改色
- **WHEN** 使用者在已送出的歷史輪把一段文字改為黃色
- **THEN** 前端 MUST 呼叫已完成輪次標記端點，卡片 MUST 顯示只影響之後上下文的說明
