版本：v0.3

## 0. 提案定稿前置

- [x] 0.1 新增 probes/history_data_controls_probe.py，實錄現有刪除競態、逐筆刪除半刪、時間欄位、存檔欄位與 Redis DEL／BGREWRITEAOF 對 AOF 的影響；原樣輸出存 probes/results/history-data-controls-probe.txt。
- [x] 0.2 提案輪雙通道已跑（紅隊、架構皆 NOT CLEARED），v0.2 依藥方改稿；探針補 echo_*、reserved_expired_still_pending、aof_rewrites 三組實錄。
- [x] 0.3 v0.2 回驗：紅隊 B1 殘留、架構 N1／N2，v0.3 改稿；探針補 aggregate_* 四行。
- [x] 0.4 原通道回驗 v0.3：紅隊 CLEARED、架構 CLEARED，提案定稿；採納架構 followup（重置條件收窄為設定鍵無法以目前金鑰解密，金鑰仍在時不重置）。
- [x] 0.5 待 override-three-choices（0.5.0，revised_marks、USER_OVERRIDE）實作完成，從其分支接續；依負責人 2026-12-09「全部批准」以定稿版 contract-delta.md 為批准範圍，按 override-three-choices 之後的順序套用到 contracts/openapi.yaml。實作時以 git merge 合入 settings-risk-action e3aa6c4（含 725ee44），契約 0.6.0→0.7.0；不依賴 revised_marks 與 PATCH marks（遮罩版以 getattr 讀，缺席時正確）。

## 1. 先寫驗收

- [x] 1.1 新增 services/gateway/tests/test_history_retention.py：選項驗證、縮短須確認、設定毀損 503、到期判準不受改名與 lease 修復影響、清掃失敗仍隱藏（續聊雲端轉接器呼叫 0 次）、pending 不到期、清掃 CAS 衝突跳過、reserved 租約逾期可到期並被清掃（test_expired_reserved_lease_is_swept）、清掃期間設定變更不刪（test_sweep_uses_settings_snapshot）；保存紅測試輸出。
- [x] 1.2 新增 services/gateway/tests/test_history_purge.py：確認字錯誤零刪除、原子刪除（注入失敗後會話數為全數或零）、started 中刪除不復活、AOF 重寫失敗回 compacted=false、備份刪除與失敗明示、vault 檔與假金鑰環條目不變、刪除全部與清掃後 <data_dir>/settings/ 檔案清單與雜湊不變（test_purge_and_sweep_keep_settings_dir）、金鑰不可用／設定毀損／備份錯誤旗標下 purge 仍成功、重寫計數未增加或刪除前已有重寫進行中時 compacted=false；保存紅測試輸出。
- [x] 1.3 新增 services/gateway/tests/test_history_export.py：遮罩版不含任何助手回答與合成敏感字串（SAFE／SENSITIVE／HIGH_RISK／本地／覆寫／pending 各輪）、跨輪回聲（第 1 輪身分證號、第 3 輪回答引用）、SAFE 輪上下文含前輪遮罩、整體判定有範圍而當則 spans 為空（test_masked_aggregate_only_span）三條負例、原文版未確認 422、任一會話損毀 503 不產生本體、到期會話不匯出；test_architecture.py 新增匯出模組禁匯入出境模組；test_origin_guard.py 新增跨源 purge／export／PUT 403、PUT 非 JSON 415。
- [x] 1.4a 擴充 services/gateway/tests/test_storage_bootstrap.py：金鑰遺失 → 刪除全部 → 初始化後設定鍵重置並印 HISTORY_RETENTION_RESET、retention 與會話端點正常；仍有會話或備份時拒絕且設定鍵不變；對照組：金鑰仍在時刪除全部再初始化，保留期限不變、不印重置狀態。
- [x] 1.4 新增稽核日誌負例（caplog 不含合成標題、訊息、會話 ID）。
- [x] 1.5 新增 apps/web/src/DataControls.test.tsx：確認字未輸入不送出、含原文取消不送出、預設遮罩版、殘留失敗訊息、不寫 localStorage／IndexedDB；保存紅測試輸出。
- [x] 1.6 真棧實錄改放新探針 probes/history_data_controls_live.py（原探針保留提案輪實錄不動）：真棧 purge Lua 原子性、purge 後 AOF 不含標記、put-setting 在 128 會話時仍可寫。

## 2. 實作

- [x] 2.1 history_redis.py 新增 purge 與 put-setting 模式、BGREWRITEAOF 與完成輪詢；history.py 新增設定讀寫、到期過濾、清掃與 purge；1.1、1.2 passed。
- [x] 2.2 新增 history_export.py 與三條端點、HistoryGuard 擴及 PUT、ErrorBody 增補（偏離：不加 conversation_models.ErrorCode，見 contract-delta.md「實作落點」）；1.3、1.4 passed。
- [x] 2.3 app.py lifespan 啟動清掃與每小時工作、刪除計數觸發重寫；history_ops 抽出備份刪除共用檢查。
- [x] 2.4 設定頁資料控制區塊；1.5 passed。

## 3. 收尾

- [ ] 3.1 真棧實錄（已跑 probes/results/history-data-controls-live.txt：128 會話寫設定、purge 後 AOF 無標記、清掃 CAS、HTTP 確認字；保留 30 天＋調快時鐘以單元測試 Clock 覆蓋，未在真棧跑；負責人實測設定頁待做）：保留 30 天＋調快時鐘的合成會話被清掃、刪除全部後 AOF 與備份目錄不含舊密文標記、匯出檔下載；負責人實測設定頁。
- [ ] 3.2 實作 PR 跑 S 檔雙通道一輪；合併態 make gate 全綠後更新 M-140～M-147 狀態；同步主規格 persistent-conversations 與 web-console。
- [x] 3.3 修訂 docs/decisions/ADR-0003-history-persistence.md:15「活資料保留至手動刪除」為「保留至手動刪除、刪除全部或使用者設定的保留期限到期」，並補遮罩版匯出不含助手回答的理由。
