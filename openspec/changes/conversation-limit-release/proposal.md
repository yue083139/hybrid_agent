# 保存撞會話上限時立即收尾 v0.1

檔位：B（會話資料寫入與 API 語意；不改出境路徑、判定口徑、憑證與契約）。
選擇在 `ConversationStore.complete` 內把「確定未寫入」的 `HISTORY_LIMIT` 轉為該輪 `failed`／`HISTORY_LIMIT` 並清除預約；代價是已生成的回答不保存；驗收測試可證偽。
選擇只處理 `HISTORY_LIMIT`，其他保存錯誤維持租約到期轉 `REQUEST_OUTCOME_UNKNOWN`；代價是那些情境仍等 300 秒；理由見 design D2。
收尾寫入本身失敗時吞掉、仍回原 `HISTORY_LIMIT`，退回現況的租約到期路徑；不新增重試。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-096。

## Why

PR #37 實作輪紅隊點出、本卡重現證實：會話輪次生成完成後，`complete()` 保存時若加密前 envelope 超過每會話 2 MiB（`services/gateway/src/hybrid_gateway/history.py:106`「if len(payload) > 2 * 1024 * 1024:」），`HistoryError("HISTORY_LIMIT")` 直接拋出，不呼叫 `store.fail`。預約停在 `started`，`pending_request_id` 不清，該會話對任何新請求回 `CONVERSATION_BUSY`，直到 300 秒租約到期後由 `get()` 轉成 `REQUEST_OUTCOME_UNKNOWN`——結果其實是已知的（確定未寫入），卻被呈現為未知。長思考約 20 輪即可能撞上限（`openspec/changes/local-thinking-fold/design.md:32`「長思考約 20 輪即可能撞 `HISTORY_LIMIT`」），屬已可觸發的產品錯。

## What Changes

- `complete()` 保存遇 `HISTORY_LIMIT` 時，以同一 token 呼叫 `fail(cid, token, "HISTORY_LIMIT")`：該輪 `status=failed`、`error_code=HISTORY_LIMIT`、`result=null`，清除 `reservation` 與 `pending_request_id`，再拋原錯誤（API 仍回 429 `HISTORY_LIMIT`）。
- 以相同 `request_id` 重送沿用既有 failed 重放語意：回 429 `HISTORY_LIMIT`，不重新生成、不再呼叫雲端。
- 使用者可立刻以新請求續聊或刪除會話，不需等租約。
- 不改契約（turn `error_code` 列舉已含 `HISTORY_LIMIT`，`contracts/openapi.yaml:1279`「- HISTORY_LIMIT」）、不改前端文案、不改上限數值。

## Capabilities

### New Capabilities

無。

### Modified Capabilities

- persistent-conversations：「加密、限額與不確定結果」新增「保存撞上限立即收尾」情境。

## Impact

`services/gateway/src/hybrid_gateway/history.py`、新增 `services/gateway/tests/test_conversation_limit_release.py`、矩陣一行。無新依賴、無 migration。
產品現在要不要：已證實的 bug（紅隊點出＋下方重現），使用者撞上限時會話被鎖 5 分鐘且結果顯示錯誤；修正成本為一次額外的小寫入（失敗輪不含 result，遠小於上限）。
對標：不適用——修正既有狀態機收尾，不引入新功能；沿用本卡所屬 chat-history-persistence 的 failed／unknown 二分（寫入確定未發生為 failed，不確定為 unknown）。

## 事實輸出

基線 `git rev-parse origin/dev`：

~~~text
2b8050492e0e70be206fbcd20fc6e111e74f8927
~~~

原碼跑驗收（第一輪回答 3 MiB，回 429 後立即讀會話）：

~~~text
E           AssertionError: assert '495156d1-2b07-4fef-80ca-244a30986e7d' is None
1 failed in 13.40s
~~~

即 429 之後 `pending_request_id` 仍為該輪 request_id。
