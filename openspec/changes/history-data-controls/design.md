# 設計：會話資料控制

版本：v0.3

v0.3：依 v0.2 回驗改稿——紅隊 B1 殘留（整體判定範圍不存檔，CLOUD_MASKED 輪使用者訊息改為 withheld）；架構 N1（金鑰遺失後刪除全部再初始化，殘留設定鍵致永久 503，初始化改為一併重置設定鍵）、N2（規格「原密文保持」與刪除全部的互斥）。

v0.2：依提案輪雙通道（紅隊 1B/2M/2m、架構 1B/2M/1m）改稿——遮罩版不輸出助手回答（B1/M1/M2）、reserved 逾期可到期（M3）、AOF 重寫序列化與計數判定（M4）、purge 只依賴 Redis（m1）、清掃比對設定密文（m2）。

## 現況實錄（提案期探針）

指令：`services/gateway/.venv/Scripts/python.exe probes/history_data_controls_probe.py`（第一段用測試 `MemoryBackend` 與合成資料；第二段在無網路、tmpfs、產品同一 digest 的探針容器跑 Redis）。原樣輸出存 `probes/results/history-data-controls-probe.txt`：

```
delete_stale_revision: REVISION_CONFLICT
delete_current_revision: OK
read_after_delete: CONVERSATION_NOT_FOUND
keys_after_delete: 0
delete_while_reserved: OK
start_after_delete: CONVERSATION_NOT_FOUND
delete_while_started: OK
renew_after_delete: CONVERSATION_NOT_FOUND
complete_after_delete: CONVERSATION_NOT_FOUND
keys_after_complete: 0
sequential_delete_outcomes: OK,OK,HISTORY_UNAVAILABLE,OK,OK
keys_after_partial_delete_all: 1
updated_at_moves_on_rename: True
created_at_stable_on_rename: True
stored_turn_fields: context,created_at,error_code,marks,message,request_id,result,status,target
stored_message_is_raw: True
stored_answer_is_restored: True
reserved_expired_still_pending: True
echo_current_turn_spans: 0
echo_context_level: SENSITIVE
echo_restored_answer_contains_prior_secret: True
aggregate_current_turn_spans: 0
aggregate_context_level: SENSITIVE
aggregate_sent_text_masked: True
aggregate_stored_message_still_raw: True
redis_version: 7.4.11
auto_aof_rewrite: {'auto-aof-rewrite-min-size': '67108864', 'auto-aof-rewrite-percentage': '100'}
aof_files_with_marker_after_set: 1
aof_files_with_marker_after_del: 1
aof_rewrites_field_present: True
aof_files_with_marker_after_rewrite: 0
aof_last_bgrewrite_status: ok
aof_rewrites_increased_after_del: True
waitaof_after_rewrite: ['1', '0']
PROBE_DONE
```

讀法：

- 單筆刪除只核 revision、不核 reservation（`services/gateway/src/hybrid_gateway/history.py:195`「async def delete」）；reserved 或 started 期間刪除都成功，之後 start／renew／complete 皆回 `CONVERSATION_NOT_FOUND`，會話不復活。本卡沿用此語意。
- 逐筆刪除不是原子操作；中途失敗留下部分會話（`keys_after_partial_delete_all: 1`）。
- `updated_at` 會隨改名移動；且 `get()` 修復逾期 lease 時也會 `save()` 推進 `updated_at`（`history.py:172`「await self.save(e, old)」）。因此不能用 `updated_at` 判到期。
- 存的是**使用者原文**與**本機還原後的回答**；遮罩版文字不另存。還原用全域對照表、存檔只存當則 spans，後輪回答可吐出前輪原文（`echo_restored_answer_contains_prior_secret: True`，提案輪紅隊 B1 重現）。
- 整體判定的命中範圍會投影到當則訊息並在出境時遮罩，但存檔的 `result.spans` 只取當則逐則判定（`services/gateway/src/hybrid_gateway/conversation_context.py:156`「current = decisions[-1].result.spans」），整體範圍（同檔 :173「aggregate.result.spans」）不存（`aggregate_current_turn_spans: 0`、`aggregate_sent_text_masked: True`、`aggregate_stored_message_still_raw: True`，v0.2 紅隊回驗 leak2 重現）。
- reserved 而租約逾期者 `get()` 不修復，永遠 pending（`reserved_expired_still_pending: True`）。
- Redis `DEL` 後舊密文仍留在 AOF 檔，直到重寫；自動重寫門檻 64 MiB 且翻倍，個人用量下幾乎不會觸發。`BGREWRITEAOF` 後舊密文從 AOF 目錄消失，`INFO persistence` 的 `aof_rewrites` 計數增加，之後 `WAITAOF` 照常回 `[1, 0]`。

## 對標（知識時點：2026-12-09 讀取；來源代號沿用 docs/reviews/settings-page-benchmark.md 第 6 節）

| 產品 | 保留期限 | 刪除全部 | 匯出 |
|---|---|---|---|
| Gemini（消費版）[M1] | 「3、18 或 36 個月」或「Don't auto-delete history」，**預設 18 個月**；手動或自動刪除時「immediately start the process」 | All time 刪除 | 未查得 |
| ChatGPT [G2][G3] | 無使用者設定；刪除後 30 天內永久刪除屬政策（G3 只取得摘要） | Delete all | 設定頁申請資料副本；交付機制本次未讀到原文（G2 指向另一篇未讀） |
| Claude [A6] | 無使用者設定 | 刪全部對話未查得 | Settings > Privacy > Export data；「download link via email」，連結「expire 24 hours」且「may work only once」 |
| Open WebUI [O4] | 未見 | Settings > Data Controls「Delete All Chats」，警語「This action is permanent.」，未見輸入確認字 | 「Export Chats」把全部對話下載成單一 JSON；無信件或時效 |
| Jan [J1] | 未見 | Factory Reset 需輸入 RESET | 資料夾可直接搬移 |

裁剪：

- 期限選項取 Gemini 的「不刪＋數檔」形式，但檔位縮到 30／90／365 天：本機單人、上限 128 會話，月級比 18 個月更符合「機密不久留」。預設**不限**而非 Gemini 的 18 個月：現有資料無人預期會被自動刪，升級後默默刪除屬資料遺失。
- 刪除全部採 Jan 的輸入確認字，比 Open WebUI 只有警語更強；刪除不可逆屬本產品機密定位。
- 匯出取 Open WebUI 的直接下載 JSON；不取 Claude／ChatGPT 的信件連結（本機無帳號與郵件，且寄信本身即出境）。商用兩家匯出的都是平台已持有的原文；本產品多一層「遮罩版」選項，因匯出是資料離開加密庫的唯一使用者路徑。

## 決策

證偽欄寫「計畫新增」者為實作輪 tasks 1.x 才落地的測試；判據寫在同一行，紅測試輸出於該 task 保存。

### D1 保留期限選項與預設

選項 `null`（不限）、30、90、365；預設 `null`。設定存於 Redis 鍵 `history:v1:settings`，以會話 Fernet 加密，內容 `{version:1, retention_days, revision}`；寫入走 CAS（revision 不符回 `REVISION_CONFLICT`）並 WAITAOF。鍵不存在＝不限；鍵存在但解密或驗證失敗＝`HISTORY_CORRUPT`，**全部會話讀寫端點**固定 503（無法判斷何者到期就不呈現任何會話）；唯一例外是刪除全部（D4）。設定鍵的建立不得走現有 create 模式：現有 Lua 在 create 時數 `history:v1:conversation:*` 達 128 即回 `-2`（`services/gateway/src/hybrid_gateway/history_redis.py:16`「if #current>=128 then return -2 end」），實作新增專用 `put-setting` 模式，不受會話數上限影響、也不計入。

- 證偽：預設值屬取捨，理由見對標裁剪第一條。毀損 503 為計畫新增 `test_history_retention.py::test_corrupt_settings_fail_closed`，判據：設定鍵寫入非法密文後 list／get／chat 皆回 503 且雲端轉接器呼叫 0 次。

### D2 到期判準＝最後一則已定案訊息時間

`last_activity = max(conversation.created_at, 最後一則 status≠pending 輪次的 created_at)`；`last_activity < now − days×86400` 即到期。不用 `updated_at`：探針 `updated_at_moves_on_rename: True`，且 lease 修復會推進它，改名或單純列出都會延長保留。

**免到期只限租約仍有效**：`reservation` 存在且 `now < reservation.lease` 的會話不到期、清掃跳過。租約已逾期者（含 reserved 未 started 而逾期，探針 `reserved_expired_still_pending: True`：`history.py:166`「if r and r.phase == "started" and self.clock() >= r.lease:」只修 started）一律依上式判定，清掃不跳過。

- 證偽：探針輸出證明 `updated_at` 會被非內容操作推進、reserved 逾期會永遠 pending。計畫新增 `test_history_retention.py::test_rename_does_not_extend_retention`（判據：改名後仍到期）與 `::test_expired_reserved_lease_is_swept`（判據：reserved 且 lease 逾期、最後已定案輪次超期的會話被清掃刪除）。

### D3 先邏輯隱藏、再物理刪除

`ConversationStore.load()` 之後統一過濾：到期者在 `get`／`list`／`update`／`reserve`／`export` 一律視為 `CONVERSATION_NOT_FOUND` 或不列出，**不得用於生成或出境**。物理刪除由清掃工作執行：lifespan 啟動後立即一次、之後每 3600 秒一次、`PUT` 保留期限成功後立即一次；同一行程以 `asyncio.Lock` 單飛（gateway 本身已有 LifecycleLock 保證單行程）。

清掃刪除用新 Lua 模式 `sweep-delete`：KEYS＝會話鍵與 `history:v1:settings`，ARGV＝載入時的會話密文與**清掃開始時讀到的設定密文**；任一不符即不刪（回 0，下輪再試）。因此清掃途中使用者放寬或改為不限，不會以舊天數刪除。清掃失敗不影響邏輯隱藏，狀態經 `GET /v1/conversations/retention` 的 `last_sweep` 明示，介面紅字顯示。

- 證偽：計畫新增 `test_history_retention.py::test_sweep_failure_still_hides_expired`（判據：後端刪除注入 `HISTORY_UNAVAILABLE` 後，到期會話的讀取回 404、續聊雲端轉接器呼叫 0 次、匯出不含該會話）與 `::test_sweep_uses_settings_snapshot`（判據：清掃讀設定後、刪除前把期限改為不限，該會話仍存在）。

### D4 刪除全部＝原子刪除，只依賴 Redis 可用

新增 Lua 模式 `purge`：在單一 EVAL 內 `KEYS history:v1:conversation:*` 逐一 `DEL`，回傳刪除數，之後同連線 WAITAOF。不檢查 reservation，與單筆刪除一致（探針 `delete_while_started: OK`、`complete_after_delete: CONVERSATION_NOT_FOUND`）：進行中請求之後的 start／renew／complete／fail 全部 CAS 失敗而不復活；已送出的雲端呼叫無法撤回，介面確認框明示。清除後才建立的會話不受影響。不刪 `history:v1:settings`。

purge **不解密、不經 `store_for()`**：不受 `storage_available`、`history_backup_error`、會話金鑰不可用、設定鍵毀損或會話數超過 128 的影響，只要 Redis 通過既有 `check()` 即可執行，讓使用者在其他會話端點故障時仍能清除。`deleted` 不設上限，如實回報刪除數。

**金鑰遺失後的復原（v0.3，架構 N1）**：使用者遺失會話金鑰 → 刪除全部 → `history_ops init-key` 產生新金鑰時，殘留的 `history:v1:settings` 是舊金鑰密文，若照留會讓全部會話端點永久 503。現行初始化判斷有無資料只看會話鍵與備份（`services/gateway/src/hybrid_gateway/storage_ops.py:137`「history_keys = await history_backend.keys()」、:156「has_data=bool(history_keys) or backup_present,」）。改為：初始化時須**同時**滿足三條才以 CAS 刪除設定鍵（保留期限回到不限）並在輸出加印固定狀態行 `HISTORY_RETENTION_RESET`：①除設定鍵外沒有任何會話鍵；②受管備份目錄為空；③設定鍵**無法以本次初始化使用的金鑰解密**（即初始化開始時金鑰環無 `history-master-key`、本次新產生金鑰）。金鑰仍在時一律不重置：設定鍵可解密就保留；不可解密屬毀損，照現行固定拒絕、原密文保持。仍有會話鍵或備份時照現行拒絕，不動設定鍵。（v0.3 定稿後採納架構回驗 followup 收窄。）**實作輪 P1 回稿**：重置須在寫入新金鑰（ensure_key）**之前**完成——金鑰缺席時設定鍵必定解不開，③即成立；若先寫金鑰再重置，重置 CAS 失敗後重跑 init 時金鑰已在、③不再成立而永久 503。守門 `test_storage_bootstrap.py::test_reset_failure_then_rerun_init_recovers`。

- 證偽：探針 `keys_after_partial_delete_all: 1` 證明逐筆做法會半刪，故需原子腳本。計畫新增 `test_history_purge.py::test_purge_during_started_request_does_not_revive`（判據：started 中 purge 後 complete 回 404、會話數 0）與 `::test_purge_works_when_key_or_settings_broken`（判據：會話金鑰不可用、設定鍵毀損、備份錯誤旗標三種情況下 purge 皆 200 且會話數 0）；計畫新增 `test_storage_bootstrap.py::test_lost_key_purge_then_init_resets_retention`（判據：以金鑰 A 寫入設定鍵與會話 → 移除金鑰環條目 → purge → 初始化，輸出含 `HISTORY_RETENTION_RESET`，之後 GET／PUT retention 回 200 且 `retention_days` 為 null、會話建立與讀取正常；對照組：金鑰仍在時寫入 `retention_days=30` → purge → 初始化，輸出不含 `HISTORY_RETENTION_RESET`，設定鍵密文與 `retention_days=30` 不變）與 `::test_init_keeps_settings_when_data_remains`（判據：仍有會話鍵或備份時初始化拒絕且設定鍵密文不變）。

### D5 刪除後重寫 AOF；備份邊界

重寫一律經 `compact()`，與 purge、清掃共用**同一把 `asyncio.Lock`** 序列化，步驟：

1. 刪除與 WAITAOF 完成後，輪詢 `INFO persistence` 至 `aof_rewrite_in_progress:0` 且 `aof_rewrite_scheduled:0`（排除刪除前已開始、其 fork 快照仍含舊密文的重寫）；
2. 此時讀 `aof_rewrites` 為 n0，送 `BGREWRITEAOF`；
3. 輪詢至 `aof_rewrite_in_progress:0`、`aof_rewrite_scheduled:0`、`aof_rewrites > n0` 且 `aof_last_bgrewrite_status:ok`；
4. 上限 30 秒，任一條件不成立回 `compacted: false`。

清掃每輪若自上次成功重寫以來有任何刪除（含單筆刪除、清掃、重寫失敗的刪除全部）即重寫一次；啟動清掃一律重寫一次，補上次行程未完成者。重寫失敗不回滾已刪資料，介面顯示「已刪除，但本機日誌檔中的舊密文尚未清除，下次清掃重試」。（實作輪 P2 回稿：「自上次成功重寫以來」以單調刪除計數判定——送出 BGREWRITEAOF 前記值，完成時計數未變才清除待重寫旗標；重寫期間的刪除留待下一輪。守門 `test_history_purge.py::test_deletion_during_rewrite_keeps_dirty`。）

刪除全部同時刪除受管備份目錄下全部 `backup-*`（沿用 `prune_backups` 的符號連結與父目錄檢查，`services/gateway/src/hybrid_gateway/history_ops.py:41`「if item.is_symlink() or not item.is_dir()」）；失敗回 `backups: "failed"`。保留期限清掃**不**動備份：備份仍按 7 天政策清理，故到期會話最多在備份中多留 7 天，介面與規格明示。不宣稱物理抹除：舊密文以會話金鑰加密，檔案系統層殘留不在本卡範圍。

- 證偽：探針 `aof_files_with_marker_after_del: 1`、`aof_files_with_marker_after_rewrite: 0`、`aof_rewrites_field_present: True`、`aof_rewrites_increased_after_del: True`、`waitaof_after_rewrite: ['1', '0']`。計畫新增 `test_history_purge.py::test_compaction_requires_rewrite_after_delete`（判據：假後端讓 `aof_rewrites` 不增加或刪除前已有重寫進行中時回 `compacted: false`）。

### D6 刪除全部與清掃不影響金鑰與設定檔

刪除全部與保留期限清掃只動 Redis 會話鍵、受管備份目錄與 AOF；`vault.db`、OS 金鑰環的 `master-key` 與 `history-master-key`、`history:v1:settings`，以及 `<data_dir>/settings/` 下全部檔案（跨卡約束：provider-controls 的 `provider-controls.json`、settings-risk-action 的 `high-risk-action.json`，存使用者的停用與處置選擇）一律不變。刪除實作只以明確鍵名前綴與受管備份根下 `backup-*` 為目標，不得以 `data_dir` 為根做遞迴刪除。不做「換會話金鑰以密碼學抹除」：會破壞既有備份的可還原性，且 `persistent-conversations` 規格已禁止自動換金鑰。

- 證偽：計畫新增 `test_history_purge.py::test_purge_keeps_vault_and_keys`，判據：刪除前後 vault 檔 SHA-256 與假金鑰環兩個條目相同；計畫新增 `::test_purge_and_sweep_keep_settings_dir`，判據：在 `<data_dir>/settings/` 放合成 `provider-controls.json`、`high-risk-action.json` 及一個額外檔，刪除全部與清掃後目錄檔名清單與各檔 SHA-256 不變；架構測試禁止 purge 模組匯入 `vault`。

### D7 匯出格式與通道

`POST /v1/conversations/export`，body `{mode: "masked" | "original", confirm_plaintext?: true}`；回 200 `application/json`，`Content-Disposition: attachment; filename="hybrid-agent-history-<UTC 日期>-<mode>.json"`，`Cache-Control: no-store`。先載入並驗證全部未到期會話，**任一會話讀取失敗整次 503、不產生部分檔案**；全部成功才序列化。瀏覽器以 Blob 觸發下載，不寫 localStorage／IndexedDB。`history_export.py` 不得匯入 `egress`、`providers`、`httpx`、`ollama_client`。gateway 不在磁碟留明文副本。

- 證偽：計畫新增 `test_architecture.py::test_export_has_no_egress_imports`（判據：AST 掃出禁匯入即紅，附變異實錄）與 `test_history_export.py::test_partial_corruption_yields_no_file`（判據：一筆密文損毀時回 503、回應本體不含任何會話欄位）。

### D8 遮罩版內容規則（預設）

前提一（探針 `echo_restored_answer_contains_prior_secret: True`）：上下文還原用的是跨全部上下文列的全域對照表（`services/gateway/src/hybrid_gateway/conversation_context.py:172`「merged, masked, mapping = project(」），存檔卻只存當則 spans（`services/gateway/src/hybrid_gateway/api/conversations.py:176`「result.spans = prepared.current_spans」）。所以任一輪的回答都可能含前輪原文，且 SAFE 輪的上下文也可能含已遮罩的歷史列。**無法以已存欄位證明任何助手回答不含原文**。

前提二（v0.3，探針 `aggregate_stored_message_still_raw: True`）：整體判定範圍投影到當則訊息後出境遮罩，但不存檔（見「現況實錄」），所以 route=CLOUD_MASKED 的輪次，即使當則 spans 為空，訊息中仍可能有出境時被遮罩、已存欄位卻涵蓋不到的原文。**只有 route=CLOUD（整段上下文未遮罩直接出境）的訊息可證明與出境內容相同**，故：

| 輪次 | message | answer、thinking |
|---|---|---|
| completed、route=CLOUD、reason_code ≠ USER_OVERRIDE | 以**整個會話所有輪次**的 spans、highlights、marks、revised_marks 範圍取出的原文子字串聯集，逐一換成 `〔遮罩:類型〕` | 不輸出 |
| 其他（route=CLOUD_MASKED、LOCAL 或 BLOCK、level=HIGH_RISK、reason_code=USER_OVERRIDE、failed、unknown、pending） | 不輸出，`withheld: true` | 不輸出 |

判定看 route 與 reason_code，不看 level（本地生成 SAFE 輪同樣 withheld）。子字串聯集跨輪套用：第 1 輪的身分證號若在第 3 輪訊息中原樣出現，同樣替換。任一範圍越界或欄位不符即該輪 withheld，不報錯。非預設格式「新對話 n」的標題換成「〔已略標題〕」。保留時間、等級、類別、路由、狀態等中繼資料。要完整內容者用含原文版（D9）。

**與 override-three-choices（0.5.0）的依賴**：本表的 `reason_code=USER_OVERRIDE`（含原文照送）與 `ConversationTurn.revised_marks` 來自該卡；本卡實作排在其後。若套用時 `revised_marks` 尚不存在，視同 null，聯集只取其餘三者。

- 證偽：可證偽。探針 `echo_*` 三行重現跨輪回聲，`aggregate_*` 四行重現整體範圍不存檔。計畫新增 `test_history_export.py::test_masked_never_contains_span_text`（判據：合成身分證號、手機、email 分佈在 SAFE／SENSITIVE／HIGH_RISK／本地／覆寫輪次，輸出 JSON 不含任一合成敏感字串）、`::test_masked_cross_turn_echo`（判據：第 1 輪訊息含合成身分證號、第 3 輪回答引用之，輸出不含該號碼）、`::test_masked_safe_turn_with_masked_history`（判據：SAFE 輪上下文含前輪已遮罩列，輸出不含該原文）、`::test_masked_aggregate_only_span`（判據：整體判定有範圍、當則 spans 為空的 CLOUD_MASKED 輪，輸出不含該原文且 `withheld: true`）。

### D9 含原文版須明確確認

`mode: "original"` 未帶 `confirm_plaintext: true` 回 422 `HISTORY_CONFIRMATION_REQUIRED`。介面預設選遮罩版；選含原文時先跳確認框說明「匯出檔為未加密明文，含遮罩前原文、還原後回答與本機思考，離開本工具後不受保護」，勾選後才送出。原文版輸出完整 `Conversation`（不含內部 reservation）。

- 證偽：屬取捨（API 旗標無法抵擋同源惡意碼，只防介面錯誤與誤操作），理由：同源保護已由 OriginGuard／HistoryGuard 負責；計畫新增 `test_history_export.py::test_original_requires_confirmation`，判據：缺旗標回 422 且本體不含會話欄位。

### D10 稽核日誌只記計數

logger `hybrid_gateway.history`，每事件一行：`id=<隨機 16 hex> action=purge deleted=<n> backups=<ok|failed|none> compacted=<bool>`；`action=retention_sweep deleted=<n> skipped=<n> status=<ok|failed>`；`action=retention_set days=<n|none>`；`action=export mode=<masked|original> conversations=<n>`。不記會話 ID、標題、訊息、回答。不另建持久稽核庫。

- 證偽：計畫新增稽核負例，判據：`caplog` 擷取四種事件，不含合成標題、訊息與會話 ID。

### D11 確認字與 API 形狀

刪除全部：`POST /v1/conversations/purge`，body `{confirmation: "DELETE_ALL_CONVERSATIONS"}`，不符 422 `HISTORY_CONFIRMATION_REQUIRED`；介面要求輸入「刪除全部」四字才啟用按鈕。保留期限：`GET`／`PUT /v1/conversations/retention`；縮短期限（含由不限改為有限）時 body 必帶 `acknowledge_deletion: true`，否則 422。三條新路徑須註冊在 `/{conversation_id}` 之前，HistoryGuard 的媒體類型檢查擴及 PUT（現只查 POST／PATCH，`services/gateway/src/hybrid_gateway/api/conversations.py:52`「if scope["method"] in {"POST", "PATCH"}」）。

- 證偽：計畫新增 `test_history_purge.py::test_wrong_confirmation_deletes_nothing`（判據：錯字回 422、會話數不變）與 `test_origin_guard.py` 跨源 purge／export 403、PUT 非 JSON 415 負例。

## fail-closed 總表

| 故障 | 行為 |
|---|---|
| 設定鍵毀損／會話金鑰不可用 | 會話讀寫與匯出端點 503，不呈現、不生成、不匯出；刪除全部仍可用 |
| 清掃刪除失敗或設定已變 | 到期會話仍邏輯隱藏；設定已變者不刪；`last_sweep.status=failed` |
| 刪除全部的 EVAL 或 WAITAOF 失敗 | 503；EVAL 原子，不會半刪；WAITAOF 失敗時介面提示「刪除結果未確認」，重按為冪等 |
| AOF 重寫未證明發生在刪除之後 | `compacted: false`，下次清掃重試 |
| 匯出任一會話讀取失敗 | 503，不產生檔案 |
| 遮罩版無法證明 | 該輪 withheld；助手回答一律不輸出 |

## 風險與未決

- 系統時鐘前跳會提早刪除：屬取捨，本機單人工具以 OS 時鐘為準；不另做單調時鐘。
- 未決 U1：刪除全部是否同時刪受管備份。**我傾向刪**（使用者意圖是「全部」；備份只含會話 AOF）；不阻塞，已寫入 D5。
- 未決 U2：是否提供含原文版。**我傾向提供但預設遮罩版＋二次確認**（使用者有權取回自己的資料，且資料本就在本機）；不阻塞，已寫入 D9。
