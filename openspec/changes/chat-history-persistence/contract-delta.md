# 會話 API 契約增補草案

版本：v0.2

狀態：負責人 2026-10-10 原文「批准 v0.2 契約草案」；本文件與 contract-delta.yaml 為獲批准增補，已落正式 contracts/openapi.yaml。

## 相容性與資料範圍

- 原 /v1/chat 仍只收當則，不自動建立會話；ChatRequest、ChatResponse、Target 不改 schema。
- 新入口以本機後端取回的歷史為權威，請求不接受 history／messages／system 或任意工具；未知欄位沿用 no-echo 422。
- 新端點覆用 /v1 的迴環 Host／Origin 保護、JSON Content-Type 與固定錯誤本體。全部會話成功及錯誤回應 Cache-Control: no-store。
- 所有 UUID 格式以同樣 UUID pattern 驗證；revision 是 >=0 整數，created_at／updated_at 為 UTC RFC3339。title 是去首尾空白後 1～80 碼位。

## 路徑

| 路徑 | 請求 | 成功 |
|---|---|---|
| POST /v1/conversations | ConversationCreate：target | 201 Conversation；後端隨機 UUID 與「新對話」序號，空 turns |
| GET /v1/conversations | 無 body | 200 ConversationList，最多 128 筆，按 updated_at 降序、ID 次排序 |
| GET /v1/conversations/{conversation_id} | UUID path | 200 Conversation，完整有序 turns |
| PATCH /v1/conversations/{conversation_id} | ConversationUpdate：expected_revision，title／target 至少一項 | 200 更新後 Conversation；pending 時拒絕修改 |
| DELETE /v1/conversations/{conversation_id} | UUID path、required query expected_revision | 204；CAS 刪除後不可續聊，未知 ID 404 |
| POST /v1/conversations/{conversation_id}/chat | ConversationChat：request_id、expected_revision、message、target | 200 ConversationChatResponse：conversation_id、revision、turn |

請求 schema 及回應欄位全部見同版 contract-delta.yaml；所有物件 additionalProperties=false。

## 回應語意

- ConversationSummary：id、title、target、revision、created_at、updated_at、pending_request_id；Conversation 再加 turns。模型設定是該會話自身 Target，不取其他會話或瀏覽器全域偏好覆寫已存設定。
- ConversationTurn：request_id、message、target、status、result、context、error_code、created_at；完整已完成輪次只有一筆 turn，result 即原 ChatResponse。status 是 pending／completed／failed／unknown。
- completed 的 result 非 null、error_code=null；pending 的 result／error_code 均 null；failed／unknown 的 result=null 且 error_code 是固定 ErrorBody.code。context 在尚未組裝時可 null。
- result 的 level／categories／reason_code 是實際完整上下文的整體風險；spans 仍只使用本輪 message 的碼位，來源與路由不變量沿用原 ChatResponse。
- ContextUsage：included_turns、omitted_turns、input_characters。歷史最多 8 個完整輪次，完整 JSON 最多 12,000 碼位，當則最多 11,000；UI 明示較舊輪次未納入，不截半輪／不生成摘要。即使當則符合 11,000，上下文 framing／JSON escaping 後仍無法容納時 413 CONTEXT_LIMIT，零生成。

## 固定錯誤

| HTTP | code／本體 | 語意 |
|---|---|---|
| 403 | ORIGIN_REJECTED | 沿用來源防護 |
| 404 | CONVERSATION_NOT_FOUND | ID 不存在或已刪除 |
| 409 | REVISION_CONFLICT、CONVERSATION_BUSY、REQUEST_CONFLICT、REQUEST_OUTCOME_UNKNOWN | 不覆寫、不同本文同 ID 不重送、不自動再次生成未知結果 |
| 409 | KEY_NOT_CONFIGURED | 原雲端 API 金鑰未設 |
| 413 | CONTEXT_LIMIT | 當則無法以完整 framing 放入限額 |
| 415 | UNSUPPORTED_MEDIA_TYPE | 變更入口必須 application/json |
| 422 | 原 ValidationErrorBody | 僅 loc／type，不回 input、msg 或未知欄位名 |
| 429 | HISTORY_LIMIT | 會話數、輪次、bytes 或 Redis 容量不足；保存／生成前拒絕，或保存生成結果時（該輪標失敗並釋放會話） |
| 502 | PROVIDER_ERROR | 不顯示上游原文；此 request_id 記錄 failed，不自動重送 |
| 503 | HISTORY_UNAVAILABLE、HISTORY_KEY_UNAVAILABLE、HISTORY_CORRUPT、VAULT_UNAVAILABLE | 耐久確認、儲存、密鑰、資料或既有 API vault 故障；不退回無記憶模式 |

非 422 錯誤只含 code；新增上述會話 codes 至 ErrorBody.code，原碼全部保留。

## 冪等與保存承諾

- 同一會話同一 request_id：相同 message／target 且 completed 時回已存 turn；不受舊 expected_revision 阻擋，不再次生成。不同 message／target 固定 409 REQUEST_CONFLICT。
- reserved 階段若當次已失聯且 300 秒 lease 過期，同 ID 可接管未生成工作；started 後逾期／結果未知轉 unknown，same ID 固定 REQUEST_OUTCOME_UNKNOWN。failed 重試返回原固定錯誤，不再次生成；新 ID 必須使用者操作。
- 真正保存成功才回 201／200／204，且 Redis 同連線 WAITAOF local=1；生成前 reservation 與 started 均需確認。網路確認不確定可能已寫入，但未確認回應一律不宣稱保存。
- 刪除後進行中結果不能重新建 key。已送出的生成不可撤回，刪除不承諾供應商不計費；冷備份還原另有操作者明確確認。

## 資料格式與批准範圍

另批准本卡 ADR-0003 的 history envelope v1 與 Redis 部署／金鑰方案；不是更改現有 vault 的 SQLite schema。正式新增 schema、路徑與 ErrorBody enum 後須落 schema、來源 guard、no-echo、故障零出境與 UI 驗收；未批准前只能跑合成探針及寫驗收。
