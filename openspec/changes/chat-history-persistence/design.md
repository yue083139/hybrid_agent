# 設計

版本：v0.2

## 背景與範圍

同一會話重開續聊，單一使用者、本機資料、各會話隔離。舊 /v1/chat、分類模型與供應商工具語意保持；不做跨會話記憶或自動摘要。負責人已批准 v0.2 契約草案，實作遵循其引用方案。

## 決策與證偽

| 決策 | 理由／代價 | 證偽欄 |
|---|---|---|
| D1 Redis 7.4.11、固定 digest、AOF always、noeviction、具名 volume、aof-load-truncated no | 符合原卡容器方向；SQLite 同樣通過持久探針但選 Redis 便於同源多分頁 CAS；代價是 sidecar 與冷備份 | conversation_store_probe.py → passed=true；原樣 JSON 見 verification.md。SQLite 也是可行替代，非能力不足。 |
| D2 redis-py==6.4.0、同一專用連線先寫再 WAITAOF 1 0 2000，確認 local=1 才認保存；連線 1 秒、socket 3 秒，Retry(NoBackoff(),0) | 避免連線池換連線使確認不屬於該次寫入、避免自動重送不確定寫入 | conversation_redis_client_probe.py → same_connection_waitaof=true、retries=0、CAS 及刪除負例通過。 |
| D3 獨立會話主密鑰、HKDF-SHA256 info=hybrid_agent/history/v1、Fernet 整份 envelope | 與 API vault 不共用資料主密鑰；備份不含金鑰。須顯式初始化，不自動重建 | conversation_crypto_probe.py → roundtrip、wrong_key_rejected、tamper_rejected、other_domain_rejected、id_swap_rejected 全 true；產品拒絕負例落 test_conversations.py。 |
| D4 每會話一個密文 key、revision 與 request_id；CAS 比對原密文後只更新單 key | 屬取捨：避免 Redis Lua 多命令沒有回滾造成部分訊息／索引成功；代價是重寫整份會話與列表解密。 |
| D5 成功結果保存且耐久確認後才回覆；生成前先耐久保存 reservation 與 started 標記；結果未知不自動重送 | 屬取捨：HTTP／SDK 無法保證外部生成 exactly-once；代價是 crash 後部分請求須人工重試新 request_id。 |
| D6 只取最近最多 8 個完整 completed 輪次，包含當則與角色 JSON framing 最多 12,000 Unicode 碼位；較舊資料仍可看 | 屬取捨：沿用目前 classify 輸入上限；不以未知 tokenizer 推估 token，也不偷偷摘要。 |
| D7 逐則與完整 JSON 重新 classify，取最高風險並投影合併全部 spans 後建立全域遮罩；只經 egress.dispatch | 屬取捨：兩層檢查增加分類成本；原文到 JSON 的碼位投影保留逐則敏感片段；全域映射解決跨輪占位符碰撞，完整上下文再檢查跨則組合風險。任何環節失敗均零出境。 |
| D8 live 不設 TTL、手動刪除；上限 128 會話／100 輪／每會話 2 MiB；受管備份 7 天 | 屬取捨：限制容量，避免 noeviction 下默默丟歷史；刪除不等於宿主機／SSD 物理抹除。 |
| D9 會話側欄、模型設定及草稿按 ID；回答完成只更新原會話；不生成雲端標題 | 屬取捨：多分頁會收到 revision conflict；UI 先重讀再要求重新送出，不覆寫另一會話。 |

## 儲存、金鑰與部署

- Redis 映像固定 redis@sha256:858f009f9709ce576febc734aa78b8f6d624b82571f9ddb6bda4377c833b3499；host gateway 僅連 127.0.0.1:16379；Compose 只發布該迴環埠。容器以 Redis 內建 non-root user 運行、移除能力與 no-new-privileges。
- 專用 history-data volume；maxmemory 256mb、noeviction、AOF always；不用 Redis 保存 API vault 或密鑰。啟動／ready 驗證上述持久設定；不合預期會話服務回 503。
- 會話 master 由 HYBRID_HISTORY_MASTER_KEY 或受信任 OS keyring hybrid_agent/history-master-key 取得。新增前驗證全部既存 envelope 可由目前金鑰解密，任一損毀或錯金鑰先拒絕，不混入新密文。初始化 CLI 只在操作者顯式執行且儲存為空時生成；已有紀錄、金鑰缺失或 backend 不可信均拒絕，不更換金鑰、不清空資料。
- 經 KDF 的 key 與明文僅在 gateway 記憶體；密文 JSON 包含 version=1、conversation_id、revision、title、target、created_at、updated_at、完整 turns 與 request 狀態。讀取驗 schema、version、ID 綁定、順序及唯一 request_id。
- Redis key history:v1:conversation:<UUID>；其他 key 只放無敏感內容的標題序號。列表 SCAN 已知 prefix、解密最多 128 個 envelope，按 updated_at 排序；不另寫 plaintext title 或訊息索引。建立數量限制在原子 Lua 中核對，預設標題先取序號；序號缺口允許。
- 一個新增／修改／完成／刪除只對 conversation key 做 CAS SET／DEL；不得在 key 已消失時重新 SET。預期密文或 revision 不符回 409；生成完成依 reservation token 再核對，不能復活已刪 key。
- 本機 Redis 只接收密文，不設無內容保護的遠端 URI 選項；資料／volume／備份均不入庫。

## 請求狀態與重試

1. 客戶端產 UUID request_id。先核對既有同 ID 的 message／target 指紋，再檢查 expected_revision；相同 completed 以原密文條件重寫並取得同連線耐久確認後回已存結果，revision 不變，即使客戶端 revision 舊也不重新生成；再確認失敗仍回固定錯誤。不同內容 409 REQUEST_CONFLICT。
2. 同會話只一筆 reservation。保存當則與 target、request_id、唯一 reservation token、reserved 階段及 300 秒 lease，耐久確認後才可進行分類。容量或保存失敗先拒絕，不出境。
3. reserved 階段逾期可由同一 request_id 的相同內容接管；持有者每次先核對 token／lease。另一請求未逾期時 409 CONVERSATION_BUSY。改名／模型更新在 pending 時拒絕，刪除仍允許。
4. 全部安全判定通過後，在同 reservation 耐久保存 started 標記，再呼叫 dispatch；若 started 保存結果未知，不呼叫雲端。單次工作總 timeout 240 秒，分類階段總 timeout 120 秒；故障仍按高危 LOCAL／BLOCK，不放行。
5. finished 的 ChatResponse、上下文計數與 completed 狀態必須 CAS 寫入及確認後才 HTTP 200。上游失敗保存 failed 與固定錯誤碼；相同 ID 不重送。寫入確認失敗 HTTP 503，不顯示已保存。
6. started 且 lease 過期／結果不確定時，重讀明示 REQUEST_OUTCOME_UNKNOWN，不以相同 ID 自動生成。用新 ID 重試須使用者明確操作；既有使用者輪次不複製，failed／unknown 不進上下文。刪除在任一時點優先，不復活資料；已在送出的外部生成不可撤回，不保證供應商零計費。

## 上下文與安全

- 本輪 message 上限 11,000 碼位；僅當則加角色 JSON framing 已超過 12,000 碼位時回 413 CONTEXT_LIMIT，不生成；歷史只用 completed 的完整使用者／助手對，不用 failed、pending 或未保存內容。從最新完整輪次往前加入；不容納則停止，不切半輪、不跳過高危內容來放行。
- 角色固定 user／assistant，原文以 ensure_ascii=false 的 JSON 序列化；標題及模型 ID 不進內容。回應 context 明示 included_turns、omitted_turns、input_characters，UI 顯示未納入的較舊輪次。
- 對每則原文與完整原文 JSON classify；SAFE < SENSITIVE < HIGH_RISK 取最高等級，categories 取聯集，不准整體 SAFE 覆蓋逐則 SENSITIVE。任一高危或故障零出境。
- 以固定 JSON 序列化建立每個 content 的原文碼位到跳脫後 JSON 碼位邊界表；逐則 spans 全數投影，與整體 spans 排序合併重疊區間，再對完整 JSON 一次全域 mask。不得只用 aggregate.masked。每個合併區間須完全位於同一 content，且兩端是完整 JSON escape 單位邊界；跨角色 framing、非法索引、無法投影或敏感結果無可證明遮罩覆蓋均高危零出境。
- 全域占位符避開全部原文既有字面量，mapping 的 JSON 片段解碼回原文後才用單次 restore；驗遮罩後 JSON 可解析、固定 roles 未變、所有逐則敏感片段均被覆蓋。產品測試永久保留換行身分識別碼／多換行統編／引號／反斜線／emoji／原文占位符及失敗零出境負例。投影探針原型見 conversation_context_probe.py，不宣稱產品已接線。
- dispatch 的 original 為完整角色 JSON、decision 為上述合併後 Decision，沿用雲端搜尋與來源保護；LOCAL 也用完整本機上下文。對外結果 level／categories／reason_code 是整體判定；spans 只標本輪 message 的碼位，避免 UI 把歷史索引套到本輪。
- 同一 client 的 ready、來源防護及 no-echo 驗證覆用原入口；接線架構測試禁止 providers／vault_secret 在 egress 之外匯入。

## 備份、刪除與回滾

冷備份：停止會話寫入與 Redis，再複製完整 AOF 目錄含 manifest；不只複製單一 incr 檔。備份附版本／digest／UTC 建立時間，無金鑰。建立備份及服務啟動時清理受管目錄中超過 7 天的備份，失敗報錯；主機停機期間不宣稱立即清理。

還原只在服務停止、操作者顯式批准時進行，驗 envelope 與金鑰再開放。還原舊備份可能重現備份時存在但之後刪除的會話，流程須明示並確認，不自動合併回 live store。刪除正常讀寫下立即不可讀取／續聊，backup 殘留最多至下一次成功清理；不宣稱物理抹除。回滾程式不刪 volume，不以不支援 version 靜默重置。

## 契約與規範界線

精確 API／schema 見 contract-delta.md。批准後才改 contracts/openapi.yaml、正式主規格及 apps/web/CLAUDE.md；分頁記憶體只限定原 /v1/chat 流程，會話工作副本也不把訊息存瀏覽器。只保留 #27 的模型 ID 偏好。web-console MODIFIED delta 在本卡統一界線，不覆寫歷史驗收實錄。

## 未決

無技術未決。儲存、金鑰、保留、故障、限額及重試皆已寫死；v0.2 契約草案已批准，按其引用 ADR 設計落地；負責人桌面／窄版實測已通過；實作終審及全量門禁尚未完成。
