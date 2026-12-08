版本：v0.1

## 0. 提案定稿前置

- [x] 0.1 新增 probes/history_data_controls_probe.py，實錄現有刪除競態、逐筆刪除半刪、時間欄位、存檔欄位與 Redis DEL／BGREWRITEAOF 對 AOF 的影響；原樣輸出存 probes/results/history-data-controls-probe.txt。
- [ ] 0.2 S 檔雙通道（紅隊＋架構）提案輪一輪；閉環後依負責人 2026-12-09「全部批准」以定稿版 contract-delta.md 為批准範圍，按 override-three-choices 之後的順序套用到 contracts/openapi.yaml。

## 1. 先寫驗收

- [ ] 1.1 新增 services/gateway/tests/test_history_retention.py：選項驗證、縮短須確認、設定毀損 503、到期判準不受改名與 lease 修復影響、清掃失敗仍隱藏（續聊雲端轉接器呼叫 0 次）、pending 不到期、清掃 CAS 衝突跳過；保存紅測試輸出。
- [ ] 1.2 新增 services/gateway/tests/test_history_purge.py：確認字錯誤零刪除、原子刪除（注入失敗後會話數為全數或零）、started 中刪除不復活、AOF 重寫失敗回 compacted=false、備份刪除與失敗明示、vault 檔與假金鑰環條目不變；保存紅測試輸出。
- [ ] 1.3 新增 services/gateway/tests/test_history_export.py：遮罩版不含合成敏感字串（SAFE／SENSITIVE／HIGH_RISK／本地／pending 各輪）、原文版未確認 422、任一會話損毀 503 不產生本體、到期會話不匯出；test_architecture.py 新增匯出模組禁匯入出境模組；test_origin_guard.py 新增跨源 purge／export／PUT 403、PUT 非 JSON 415。
- [ ] 1.4 新增稽核日誌負例（caplog 不含合成標題、訊息、會話 ID）。
- [ ] 1.5 新增 apps/web/src/DataControls.test.tsx：確認字未輸入不送出、含原文取消不送出、預設遮罩版、殘留失敗訊息、不寫 localStorage／IndexedDB；保存紅測試輸出。
- [ ] 1.6 擴充 probes/history_data_controls_probe.py：真棧 purge Lua 原子性、purge 後 AOF 不含標記、put-setting 在 128 會話時仍可寫。

## 2. 實作

- [ ] 2.1 history_redis.py 新增 purge 與 put-setting 模式、BGREWRITEAOF 與完成輪詢；history.py 新增設定讀寫、到期過濾、清掃與 purge；1.1、1.2 passed。
- [ ] 2.2 新增 history_export.py 與三條端點、HistoryGuard 擴及 PUT、ErrorCode 增補；1.3、1.4 passed。
- [ ] 2.3 app.py lifespan 啟動清掃與每小時工作、刪除計數觸發重寫；history_ops 抽出備份刪除共用檢查。
- [ ] 2.4 設定頁資料控制區塊；1.5 passed。

## 3. 收尾

- [ ] 3.1 真棧實錄：保留 30 天＋調快時鐘的合成會話被清掃、刪除全部後 AOF 與備份目錄不含舊密文標記、匯出檔下載；負責人實測設定頁。
- [ ] 3.2 實作 PR 跑 S 檔雙通道一輪；合併態 make gate 全綠後更新 M-140～M-147 狀態；同步主規格 persistent-conversations 與 web-console。
