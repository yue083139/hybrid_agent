# 串流回覆規格 delta v0.2（streaming-replies）

## ADDED Requirements

### Requirement: 串流端點必須在開始串流前完成全部判定

gateway SHALL 提供 `POST /v1/chat/stream` 與 `POST /v1/conversations/{id}/chat/stream`，請求本體分別同 `/v1/chat` 與會話入口。來源與媒體型別守衛、本體驗證、會話保留、風險判定、人工覆寫、遮罩、自訂指示附帶、出境前置檢查（供應商停用或控制設定不可用、金鑰未設、金鑰庫不可用）與會話開始 MUST 全部在回應 200 之前完成；這段的錯誤 MUST 以與非串流端點相同的狀態碼與 `ErrorBody` 回應，MUST NOT 開啟 `text/event-stream`。判定器任一環節故障且未附有效人工覆寫時，雲端轉接器（串流與非串流）呼叫次數 MUST 為 0。

#### Scenario: 判定器逾時
- **WHEN** 使用者以雲端目標呼叫任一串流端點，本地分類器逾時
- **THEN** 回應 MUST 為 200 串流並以一個 `done` 結束，其 `route` MUST 為 `LOCAL` 或 `BLOCK`（`LOCAL` 時 `done` 前 MAY 有本地 `delta`），雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 外來來源
- **WHEN** 外來 Origin 呼叫任一串流端點
- **THEN** MUST 回 403 JSON `ORIGIN_REJECTED`，MUST NOT 回 `text/event-stream`，雲端呼叫次數 MUST 為 0

### Requirement: 串流事件必須恰好以一個終止事件結束

串流 MUST 只含 `delta`、`done`、`error` 三種事件，`data` 為單行 JSON；MUST 恰好有一個終止事件（`done` 或 `error`），其後不得再有位元組。`delta` MUST 只出現在終止事件之前、且只在 `route` 為 `CLOUD`、`CLOUD_MASKED` 或 `LOCAL` 時出現。有 `delta` 時 `done` 的回答 MUST 等於全部 `delta.text` 依序串接；會話以同一 `request_id` 重送已完成的輪次時 MUST 只送已保存結果的 `done`、不送 `delta`。`error` MUST 只含 `ErrorBody` 列舉內的 `code`，MUST NOT 含上游訊息。本地模型在送出任何 `delta` 後失敗 MUST 以 `error` `LOCAL_UNAVAILABLE` 結束、會話輪次記 `failed`；在任何 `delta` 之前失敗 MUST 以 `route=BLOCK`、`reason_code=LOCAL_UNAVAILABLE` 的 `done` 結束。

#### Scenario: 拒絕路由
- **WHEN** 判定結果 `route=BLOCK`
- **THEN** 串流 MUST 只含一個 `done`，MUST NOT 含 `delta`

### Requirement: 逐段釋出不得洩漏金鑰或拆開占位符

gateway MUST 扣住上游文字中可能是未閉合占位符開頭或該家金鑰前綴的最短尾段，只釋出其餘部分，並 MUST 在釋出前以本次請求的對照表還原；對照表內的占位符 MUST NOT 被切在兩個 `delta` 之間，逐段還原的串接 MUST 等於對全文一次還原的結果（對照表外的占位符形字樣照非串流端點原樣保留）。任一時刻已送出的 `delta` 串接 MUST NOT 含完整金鑰；上游文字出現完整金鑰時 MUST 立即以 `error` `PROVIDER_ERROR` 結束。上游結束後 MUST 以與非串流端點相同的全文驗證檢查完成物件，且完成物件全文 MUST 等於逐段收到的原文串接；任一不通過 MUST 以 `error` `PROVIDER_ERROR` 結束，會話輪次 MUST 記為 `failed`。

#### Scenario: 占位符被切開
- **WHEN** `SENSITIVE` 請求的雲端回應把 `〔遮罩_1〕` 切成 `〔遮` 與 `罩_1〕` 兩段送達
- **THEN** 使用者收到的 `delta` 串接 MUST 含還原後的原片段，MUST NOT 含 `〔遮罩_1〕`，且 MUST 等於對全文一次還原的結果

#### Scenario: 回應含金鑰
- **WHEN** 雲端回應逐段送出該家金鑰全文
- **THEN** 串流 MUST 以 `error` `PROVIDER_ERROR` 結束，已送出的 `delta` 串接 MUST NOT 含金鑰全文

#### Scenario: 結尾驗證失敗
- **WHEN** 雲端回應逐段送出文字後以截斷或未完成狀態結束
- **THEN** 串流 MUST 以 `error` `PROVIDER_ERROR` 結束，會話輪次 MUST 為 `failed` 且不保存回答

### Requirement: 用戶端中斷連線即停止生成並保存已釋出部分

用戶端中斷連線時，gateway MUST 停止讀取上游（雲端與本地），MUST NOT 再釋出扣住的尾段。會話輪次 MUST 記為 `completed`，`result.stopped` 為 `true`、`answer` 為已釋出且已還原的文字（可為空字串）、`sources` 為空陣列、`thinking` 為 `null`。保存 MUST 不因 HTTP 層取消而中斷：生成與保存 MUST 在獨立於回應產生器的工作中執行。未停止的回應與輪次 MUST NOT 帶 `stopped` 鍵。

#### Scenario: 雲端回答中途停止
- **WHEN** 使用者在會話中收到 3 個 `delta` 後中斷連線
- **THEN** 上游串流 MUST 被關閉，最後一輪 MUST 為 `completed`、`result.stopped=true`，`answer` MUST NOT 含未釋出的文字

### Requirement: 串流日誌不得含回答內容

串流端點的日誌 MUST 只含既有欄位加 `stream` 與 `stopped`；`delta` 內容、扣住的尾段、使用者原文與金鑰 MUST NOT 寫入日誌。

#### Scenario: 停止與錯誤的日誌
- **WHEN** 合成訊息與合成回答各含唯一標記，串流以完成、停止、`error` 三種方式結束
- **THEN** 日誌 MUST NOT 含任一標記或金鑰
