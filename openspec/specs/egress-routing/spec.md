# 出境路由規格

## Purpose

定義已批准的本地與雲端路由、遮罩還原、出境咽喉點、來源檢查與安全錯誤輸出；同步需求不代表完整模型安全驗收已通過。

## Requirements

### Requirement: 路由必須依最終風險等級與使用者選擇決定

`SAFE` MUST 路由至使用者選定的雲端供應商並送原文；`SENSITIVE` MUST 只送遮罩後文字；`HIGH_RISK` MUST 依設定路由至本地模型回答或拒絕，MUST NOT 呼叫任何雲端轉接器；使用者選定本地模型時 MUST 一律本地回答、不呼叫雲端轉接器；本地模型不可用而設定為本地回答時 MUST 改為拒絕並附可辨識原因碼。

#### Scenario: 高危請求不出境
- **WHEN** 最終等級為 `HIGH_RISK`
- **THEN** 雲端轉接器的呼叫次數 MUST 為 0，回應的路由欄位 MUST 為 `LOCAL` 或 `BLOCK`

#### Scenario: 判定器故障時不出境
- **WHEN** 本地模型層拋出例外
- **THEN** 雲端轉接器的呼叫次數 MUST 為 0

#### Scenario: 被降級的雲端請求
- **WHEN** 使用者選定 `anthropic`，最終等級為 `HIGH_RISK`、設定為本地回答
- **THEN** 回應 `route` MUST 為 `LOCAL`，`requested_provider` MUST 為 `anthropic`

### Requirement: 遮罩後文字不得含原片段，回應必須在本機還原

送往雲端的 `SENSITIVE` 請求 MUST NOT 含任何規則層片段原文；遮罩對照表 MUST 只存在該次請求的記憶體中，MUST NOT 寫入日誌或持久化；雲端回應中的占位符 MUST 在回傳使用者前還原；`/v1/chat` 回應 MUST 含片段位置。

#### Scenario: 遮罩與還原
- **WHEN** `SENSITIVE` 請求含身分證 `A123456789`，雲端回應引用了其占位符
- **THEN** 送出的文字 MUST NOT 含 `A123456789`，回傳使用者的回答 MUST 含 `A123456789`

### Requirement: 雲端呼叫與金鑰明文取用只有單一咽喉點

攜帶使用者內容的雲端轉接器呼叫與其金鑰明文取用 MUST 經由 `egress.dispatch()`；模型清單與連線測試 MUST 只經已批准的 `egress` metadata 入口且不帶使用者內容或請求本體中的明文金鑰。轉接器模組與金鑰明文取用模組 MUST NOT 被 `egress` 以外的模組匯入，且 MUST 有自動化測試守住此約束並以變異實錄證明其會轉紅。

#### Scenario: 新增繞過咽喉點的匯入
- **WHEN** `egress` 以外的模組匯入轉接器模組或金鑰明文取用模組
- **THEN** 架構測試 MUST 判紅

### Requirement: 所有 API 端點只接受本機同源請求

所有 `/v1/*` 端點 MUST 拒絕非迴環來源、`Host` 標頭不在本機白名單、或 `Origin` 不在允許清單的請求；允許清單 MUST 預設包含 gateway 自身位址。

#### Scenario: DNS rebinding 盜用對話端點
- **WHEN** 請求來自迴環位址但 `Host` 標頭為 `evil.example:8000`，目標為 `/v1/chat`
- **THEN** MUST 回 403，且雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 同源介面的寫入請求
- **WHEN** 瀏覽器自 gateway 供應的介面送出 PUT，`Origin` 為 gateway 自身位址
- **THEN** MUST NOT 因來源檢查回 403

### Requirement: 日誌與錯誤回應不得含使用者原文、遮罩片段與金鑰

gateway 日誌 MUST 只記請求 id、等級、類別、原因碼與路由；請求格式驗證錯誤的回應 MUST NOT 回顯請求本體內容。

#### Scenario: 敏感請求的日誌
- **WHEN** 處理一則含身分證的請求並擷取全部日誌
- **THEN** 日誌 MUST NOT 含該身分證字串

#### Scenario: 格式錯誤的請求
- **WHEN** 對任一 `/v1/*` 端點送出欄位名錯誤的本體
- **THEN** 422 回應 MUST NOT 含本體中的任何字串值
