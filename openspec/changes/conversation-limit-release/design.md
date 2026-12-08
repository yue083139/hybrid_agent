# 保存撞會話上限時立即收尾 v0.1

## Context

動機與重現見 proposal。`complete()` 呼叫點唯一（`services/gateway/src/hybrid_gateway/api/conversations.py:178`「completed = await store.complete(」），其前的 dispatch 錯誤路徑已會 `fail`，唯獨保存失敗沒有。

## Decisions

### D1 收尾放在 store 層

`ConversationStore.complete` 捕捉 `save` 拋出的 `HistoryError`，碼為 `HISTORY_LIMIT` 時呼叫 `self.fail(cid, token, "HISTORY_LIMIT")` 後重拋原錯誤。放 store 層而非 API 層：「保存失敗且確定未寫入則釋放預約」是儲存狀態機的不變量，不應依賴每個呼叫者記得收尾。
證偽欄：可證偽。驗收在 API 層斷言 429 後立即 `pending_request_id is None`、該輪 `failed／HISTORY_LIMIT／result null`、新請求 200；拿掉 store 內收尾即紅。
既有 `services/gateway/tests/test_conversations.py`「test_turn_and_byte_limits_reject_without_mutating_ciphertext」原斷言 complete 撞上限後密文完全不變；規格的「原密文保持」只適用讀取損毀／金鑰不可用（主規格 `openspec/specs/persistent-conversations/spec.md:59`「原密文保持」），不含限額，故改斷言為「超量結果未寫入（每筆密文 < 1 MiB）且該輪 failed／HISTORY_LIMIT」，保留原測試防部分寫入的意圖。

### D2 只處理 HISTORY_LIMIT

`complete()` 期間 `HISTORY_LIMIT` 只有兩個來源，都是確定未寫入：加密前長度檢查（`history.py:107`，未觸及後端），以及 Redis `OutOfMemoryError`（`history_redis.py:107`，伺服器拒絕寫入）。建立時的 `-2`（128 會話上限）不會發生在 `complete`。其他錯誤如 `HISTORY_UNAVAILABLE`（耐久確認失敗，可能已寫入）、`REVISION_CONFLICT`、金鑰／損毀錯誤，寫入結果不確定或狀態已不可信，維持現況，等租約到期由 `get()` 轉 `REQUEST_OUTCOME_UNKNOWN`，符合主規格「已開始生成而結果未知」。
OOM 一項依賴倉外行為，以一次性容器探針 `probes/redis_eval_oom_probe.py` 驗證（產品固定 Redis 映像 digest，CAS 同形 EVAL 內 SET），原樣輸出存 `probes/results/redis-eval-oom-probe.json`：

~~~text
{"exception": "OutOfMemoryError", "message": "command not allowed when used memory > 'maxmemory'. script: c2a0c867878569edd93f0d00e7f209081e8f154f, on @user_script:1.", "value_after": "old", "redis_version": "7.4.11", "redis_py": "6.4.0", "at": "2026-12-08T17:27:19+00:00"}
~~~

證偽欄：屬取捨，理由是把「未知」誤標成「失敗」會讓使用者以為沒保存而重送；代價是這些情境仍等 300 秒。若能舉出 `complete` 中 `HISTORY_LIMIT` 卻已寫入的路徑，本決策即錯。

### D3 收尾失敗不遮蔽原錯誤

`fail()` 本身可能失敗：Redis 仍 OOM、租約剛好到期導致 `owns` 拒絕、讀取故障。此時吞掉 `HistoryError`，仍拋原 `HISTORY_LIMIT`，狀態退回現況的租約到期路徑。不重試，避免在容量不足時反覆寫。
證偽欄：可證偽。驗收把 `ConversationStore.fail` 換成拋 `HISTORY_UNAVAILABLE` 的假實作，斷言 API 仍回 429 `HISTORY_LIMIT`、不是 503。此測試在原碼即綠（原碼根本不呼叫 fail），守的是新收尾路徑不得以收尾錯誤遮蔽原錯誤；變異「不吞收尾錯誤」時轉紅。

### D4 回答不保存、不重生成

已生成的回答（可能已出境取得）丟棄，不另存截斷版本。相同 `request_id` 重送走既有 failed 重放（`history.py:216`「if found.status in {"failed", "unknown"}:」），回原錯誤碼，不再呼叫雲端。
證偽欄：可證偽。驗收斷言重送 429 且雲端呼叫次數仍為 1。
