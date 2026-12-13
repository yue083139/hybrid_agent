# 三家雲端規格 delta v0.2（streaming-replies）

## MODIFIED Requirements

### Requirement: 固定錯誤與文字輸出

所有轉接器 SHALL 固定目的地、上限 60 秒；只有 streaming-replies 的串流端點 MAY 讀取上游串流，非串流端點 MUST 不串流。僅允許 cloud-web-search 規定的工具 HTTP 400 單次降級，且只能在尚未送出任何 `delta` 時發生，其他錯誤不重試。只回完整非空文字，拒絕截斷、拒答、非搜尋工具與無效內容；串流時這些全文驗證 MUST 在上游結束後對完成物件執行，結果與非串流相同，逐段已送出的文字依 streaming-replies 收回。Gemini 與搜尋開啟時的 Anthropic MUST 以緩衝模式提供：全文驗證通過後才一次送出。合法搜尋區塊依 cloud-web-search 擷取來源。錯誤與日誌不得含金鑰或使用者原文，回應及模型 ID 不得含完整金鑰。

#### Scenario: 上游異常
- **WHEN** 任一家回 401、429、5xx、redirect、timeout、非法 JSON、空白或含金鑰回應
- **THEN** 返回固定 PROVIDER_ERROR（串流端點以 `error` 事件），不轉傳上游本體或例外，不額外發請求

#### Scenario: 文字與思考部分
- **WHEN** Gemini 回單一 STOP candidate 且含 thought 部分，或 Claude 回 end_turn 的 text blocks
- **THEN** Gemini 排除 thought，Claude 串接 text，只呈現非空回答；不完整回應或 cloud-web-search 未允許的非文字區塊拒絕

#### Scenario: 串流未完成
- **WHEN** OpenAI 串流以 `response.incomplete` 結束，或 Anthropic 串流的最終訊息 `stop_reason` 不是 `end_turn`
- **THEN** 串流 MUST 以 `error` `PROVIDER_ERROR` 結束，與非串流端點的結局相同
