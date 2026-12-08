# 設計：會話資料控制

版本：v0.1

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
redis_version: 7.4.11
auto_aof_rewrite: {'auto-aof-rewrite-min-size': '67108864', 'auto-aof-rewrite-percentage': '100'}
aof_files_with_marker_after_set: 1
aof_files_with_marker_after_del: 1
aof_files_with_marker_after_rewrite: 0
aof_last_bgrewrite_status: ok
waitaof_after_rewrite: ['1', '0']
PROBE_DONE
```

讀法：

- 單筆刪除只核 revision、不核 reservation（`services/gateway/src/hybrid_gateway/history.py:195`「async def delete」）；reserved 或 started 期間刪除都成功，之後 start／renew／complete 皆回 `CONVERSATION_NOT_FOUND`，會話不復活。本卡沿用此語意。
- 逐筆刪除不是原子操作；中途失敗留下部分會話（`keys_after_partial_delete_all: 1`）。
- `updated_at` 會隨改名移動；且 `get()` 修復逾期 lease 時也會 `save()` 推進 `updated_at`（`history.py:172`「await self.save(e, old)」）。因此不能用 `updated_at` 判到期。
- 存的是**使用者原文**與**本機還原後的回答**；遮罩版文字不另存。
- Redis `DEL` 後舊密文仍留在 AOF 檔，直到重寫；自動重寫門檻 64 MiB 且翻倍，個人用量下幾乎不會觸發。`BGREWRITEAOF` 後舊密文從 AOF 目錄消失，之後 `WAITAOF` 照常回 `[1, 0]`。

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

### D1 保留期限選項與預設

選項 `null`（不限）、30、90、365；預設 `null`。設定存於 Redis 鍵 `history:v1:settings`，以會話 Fernet 加密，內容 `{version:1, retention_days, revision}`；寫入走 CAS（revision 不符回 `REVISION_CONFLICT`）並 WAITAOF。鍵不存在＝不限；鍵存在但解密或驗證失敗＝`HISTORY_CORRUPT`，**全部會話端點**固定 503（無法判斷何者到期就不呈現任何會話）。設定鍵的建立不得走現有 create 模式：現有 Lua 在 create 時數 `history:v1:conversation:*` 達 128 即回 `-2`（`services/gateway/src/hybrid_gateway/history_redis.py:16`「if #current>=128 then return -2 end」），實作新增專用 `put-setting` 模式，不受會話數上限影響、也不計入。

- 證偽：屬取捨（預設值），理由：見對標裁剪第一條；鍵毀損時 503 可由實作輪 `test_history_retention.py::test_corrupt_settings_fail_closed` 證偽（紅測試輸出於 tasks 1.1 落地）。

### D2 到期判準＝最後一則訊息時間

`last_activity = max(conversation.created_at, turns[-1].created_at)`；`last_activity < now − days×86400` 即到期。不用 `updated_at`：探針 `updated_at_moves_on_rename: True`，且 lease 修復會推進它，改名或單純列出會話都會延長保留。有 reservation（pending）的會話一律不到期：新增輪次時 `created_at` 必為現在，故不衝突。

- 證偽：可證偽。上列探針輸出證明 `updated_at` 會被非內容操作推進；實作輪 `test_history_retention.py::test_rename_does_not_extend_retention` 為守門。

### D3 先邏輯隱藏、再物理刪除

`ConversationStore.load()` 之後統一過濾：到期者在 `get`／`list`／`update`／`reserve`／`export` 一律視為 `CONVERSATION_NOT_FOUND` 或不列出，**不得用於生成或出境**。物理刪除由清掃工作執行：lifespan 啟動後立即一次、之後每 3600 秒一次、`PUT` 保留期限成功後立即一次；同一行程以 `asyncio.Lock` 單飛（gateway 本身已有 LifecycleLock 保證單行程）。清掃對每個到期鍵以「載入時密文」為 expected 做 CAS 刪除；衝突或 pending 即跳過，下輪再試。清掃失敗不影響邏輯隱藏，狀態經 `GET /v1/conversations/retention` 的 `last_sweep` 明示，介面紅字顯示。

- 證偽：可證偽。實作輪 `test_history_retention.py::test_sweep_failure_still_hides_expired`：後端 delete 注入 `HISTORY_UNAVAILABLE` 後，到期會話的讀取、續聊（雲端轉接器呼叫 0 次）、匯出皆不含該會話。

### D4 刪除全部＝原子刪除，不等進行中請求

新增 Lua 模式 `purge`：在單一 EVAL 內 `KEYS history:v1:conversation:*` 逐一 `DEL`，回傳刪除數，之後同連線 WAITAOF。不檢查 reservation，與單筆刪除一致（探針 `delete_while_started: OK`、`complete_after_delete: CONVERSATION_NOT_FOUND`）：進行中請求之後的 start／renew／complete／fail 全部 CAS 失敗而不復活；已送出的雲端呼叫無法撤回，介面確認框明示。清除後才建立的會話不受影響（回應帶 `deleted` 計數）。不刪 `history:v1:settings`。

- 證偽：可證偽。探針 `keys_after_partial_delete_all: 1` 證明逐筆做法會半刪，故需原子腳本；實作輪 `test_history_purge.py::test_purge_during_started_request_does_not_revive` 與真棧 `probes/history_data_controls_probe.py` 擴充 purge 段為守門。

### D5 刪除後重寫 AOF；備份邊界

刪除全部成功後立即 `BGREWRITEAOF`，輪詢 `INFO persistence` 至 `aof_rewrite_in_progress:0` 且 `aof_last_bgrewrite_status:ok`（上限 30 秒）。清掃每輪若自上次重寫以來有任何刪除（含單筆刪除、清掃、刪除全部重寫失敗）即重寫一次；啟動清掃一律重寫一次，以補上次行程未完成者。重寫失敗不回滾已刪資料，回應 `compacted: false`，介面顯示「已刪除，但本機日誌檔中的舊密文尚未清除，下次清掃重試」。

刪除全部同時刪除受管備份目錄下全部 `backup-*`（沿用 `prune_backups` 的符號連結與父目錄檢查，`services/gateway/src/hybrid_gateway/history_ops.py:41`「if item.is_symlink() or not item.is_dir()」）；失敗回 `backups: "failed"`。保留期限清掃**不**動備份：備份仍按 7 天政策清理，故到期會話最多在備份中多留 7 天，介面與規格明示。不宣稱物理抹除：舊密文以會話金鑰加密，檔案系統層殘留不在本卡範圍。

- 證偽：可證偽。探針 `aof_files_with_marker_after_del: 1`、`aof_files_with_marker_after_rewrite: 0`、`waitaof_after_rewrite: ['1', '0']`。

### D6 刪除全部不影響金鑰

刪除全部只動 Redis 會話鍵與受管備份；`vault.db`、OS 金鑰環的 `master-key` 與 `history-master-key`、`history:v1:settings` 不變。不做「換會話金鑰以密碼學抹除」：會破壞既有備份的可還原性，且 `persistent-conversations` 規格已禁止自動換金鑰。

- 證偽：可證偽。實作輪 `test_history_purge.py::test_purge_keeps_vault_and_keys`：刪除前後比對 vault 檔 SHA-256 與假金鑰環兩個條目相同；架構測試禁止 purge 模組匯入 `vault`。

### D7 匯出格式與通道

`POST /v1/conversations/export`，body `{mode: "masked" | "original", confirm_plaintext?: true}`；回 200 `application/json`，`Content-Disposition: attachment; filename="hybrid-agent-history-<UTC 日期>-<mode>.json"`，`Cache-Control: no-store`。先載入並驗證全部未到期會話，**任一會話讀取失敗整次 503、不產生部分檔案**；全部成功才序列化。瀏覽器以 Blob 觸發下載，不寫 localStorage／IndexedDB。`history_export.py` 不得匯入 `egress`、`providers`、`httpx`、`ollama_client`（架構測試守）。不設伺服器端匯出檔：gateway 不在磁碟留明文副本。

- 證偽：可證偽。實作輪 `test_architecture.py::test_export_has_no_egress_imports` 與 `test_history_export.py::test_partial_corruption_yields_no_file`。

### D8 遮罩版內容規則（預設）

逐輪處理，只用已存欄位、不重新呼叫分類器：

| 輪次狀態 | message | answer |
|---|---|---|
| completed 且 level=SAFE | 原樣 | 原樣 |
| completed、level=SENSITIVE、route=CLOUD_MASKED | 以 spans、highlights、marks 三者聯集範圍換成 `〔遮罩:類型〕` | 將上述範圍的原文子字串逐一換成同占位符（雲端只看過占位符，回答中的原文必來自本機還原） |
| 其他（SENSITIVE 本地生成、HIGH_RISK、BLOCK、failed、unknown、pending） | 不輸出，`withheld: true` | 不輸出 |

`thinking` 一律不輸出；非預設格式「新對話 n」的標題換成「〔已略標題〕」。任一範圍越界或欄位不符即該輪 withheld，不報錯。保留時間、等級、類別、路由、狀態等中繼資料。

- 證偽：可證偽。實作輪 `test_history_export.py::test_masked_never_contains_span_text`：以合成身分證號、手機與 email 建 SAFE／SENSITIVE／HIGH_RISK／本地輪次，斷言輸出 JSON 不含任一合成敏感字串。

### D9 含原文版須明確確認

`mode: "original"` 未帶 `confirm_plaintext: true` 回 422 `HISTORY_CONFIRMATION_REQUIRED`。介面預設選遮罩版；選含原文時先跳確認框說明「匯出檔為未加密明文，含遮罩前原文、還原後回答與本機思考，離開本工具後不受保護」，勾選後才送出。原文版輸出完整 `Conversation`（不含內部 reservation）。

- 證偽：屬取捨（API 旗標無法抵擋同源惡意碼，只防介面錯誤與誤操作），理由：同源保護已由 OriginGuard／HistoryGuard 負責；負例 `test_history_export.py::test_original_requires_confirmation` 守旗標本身。

### D10 稽核日誌只記計數

logger `hybrid_gateway.history`，每事件一行：`id=<隨機 16 hex> action=purge deleted=<n> backups=<ok|failed|none> compacted=<bool>`；`action=retention_sweep deleted=<n> skipped=<n> status=<ok|failed>`；`action=retention_set days=<n|none>`；`action=export mode=<masked|original> conversations=<n>`。不記會話 ID、標題、訊息、回答。不另建持久稽核庫。

- 證偽：可證偽。實作輪以 `caplog` 擷取全部事件，斷言不含合成標題、訊息與會話 ID。

### D11 確認字與 API 形狀

刪除全部：`POST /v1/conversations/purge`，body `{confirmation: "DELETE_ALL_CONVERSATIONS"}`，不符 422 `HISTORY_CONFIRMATION_REQUIRED`；介面要求輸入「刪除全部」四字才啟用按鈕。保留期限：`GET`／`PUT /v1/conversations/retention`；縮短期限（含由不限改為有限）時 body 必帶 `acknowledge_deletion: true`，否則 422。三條新路徑須註冊在 `/{conversation_id}` 之前，HistoryGuard 的媒體類型檢查擴及 PUT（現只查 POST／PATCH，`services/gateway/src/hybrid_gateway/api/conversations.py:52`「if scope["method"] in {"POST", "PATCH"}」）。

- 證偽：可證偽。實作輪 `test_history_purge.py::test_wrong_confirmation_deletes_nothing`、`test_origin_guard.py` 新增跨源 purge／export 403 負例。

## fail-closed 總表

| 故障 | 行為 |
|---|---|
| 設定鍵毀損／會話金鑰不可用 | 全部會話端點 503，不呈現、不生成、不匯出 |
| 清掃刪除失敗 | 到期會話仍邏輯隱藏；`last_sweep.status=failed` |
| 刪除全部的 EVAL 或 WAITAOF 失敗 | 503；EVAL 原子，不會半刪；WAITAOF 失敗時介面提示「刪除結果未確認」，重按為冪等 |
| 匯出任一會話讀取失敗 | 503，不產生檔案 |
| 遮罩版任一範圍不符 | 該輪 withheld |

## 風險與未決

- 系統時鐘前跳會提早刪除：屬取捨，本機單人工具以 OS 時鐘為準；不另做單調時鐘。
- 未決 U1：刪除全部是否同時刪受管備份。**我傾向刪**（使用者意圖是「全部」；備份只含會話 AOF）；不阻塞，已寫入 D5。
- 未決 U2：含原文版是否該完全不提供。**我傾向提供但預設遮罩版＋二次確認**（使用者有權取回自己的資料，且資料本就在本機）；不阻塞，已寫入 D9。
