## ADDED Requirements

### Requirement: 路由必須依最終風險等級決定

`SAFE` MUST 路由至雲端並送原文；`SENSITIVE` MUST 路由至雲端並只送遮罩後文字；`HIGH_RISK` MUST 依設定路由至本地模型回答或拒絕，MUST NOT 呼叫任何雲端轉接器。

#### Scenario: 高危請求不出境
- **WHEN** 最終等級為 `HIGH_RISK`
- **THEN** 雲端轉接器的呼叫次數 MUST 為 0，回應的路由欄位 MUST 為 `LOCAL` 或 `BLOCK`

#### Scenario: 判定器故障時不出境
- **WHEN** 本地模型層拋出例外
- **THEN** 雲端轉接器的呼叫次數 MUST 為 0

### Requirement: 遮罩後文字不得含原片段，回應必須在本機還原

送往雲端的 `SENSITIVE` 請求 MUST NOT 含任何規則層片段原文；遮罩對照表 MUST 只存在該次請求的記憶體中，MUST NOT 寫入日誌或持久化；雲端回應中的占位符 MUST 在回傳使用者前還原。

#### Scenario: 遮罩與還原
- **WHEN** `SENSITIVE` 請求含身分證 `A123456789`，雲端回應引用了其占位符
- **THEN** 送出的文字 MUST NOT 含 `A123456789`，回傳使用者的回答 MUST 含 `A123456789`

### Requirement: 雲端呼叫只有單一咽喉點

所有雲端轉接器呼叫 MUST 經由 `egress.dispatch()`；轉接器模組 MUST NOT 被 `egress` 以外的模組匯入，且 MUST 有自動化測試守住此約束並以變異實錄證明其會轉紅。

#### Scenario: 新增繞過咽喉點的匯入
- **WHEN** `egress` 以外的模組匯入轉接器模組
- **THEN** 架構測試 MUST 判紅

### Requirement: 日誌不得含使用者原文與遮罩片段

gateway 日誌 MUST 只記請求 id、等級、類別、原因碼與路由，MUST NOT 含使用者原文、規則層片段或遮罩對照表。

#### Scenario: 敏感請求的日誌
- **WHEN** 處理一則含身分證的請求並擷取全部日誌
- **THEN** 日誌 MUST NOT 含該身分證字串
