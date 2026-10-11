版本：v0.2

## 0. 提案

- [x] 0.1 複核 localhost 固定錯誤、OS 主密鑰存在性及舊／新 API 庫計數；原樣無憑證輸出見 verification.md。
- [x] 0.2 探針驗雙 OS 主密鑰、API 密文跨程序、固定路徑、ACL 與損毀負例；probes/results 原樣報告及負例 exit=1 已保存。
- [x] 0.3 S 檔提案紅隊＋架構全卡一輪閉環，ADR-0004 與方案呈負責人批准；兩通道末行已 CLEARED，負責人於 2026-10-11 明確指示「開始實做」，批准 v0.2 與 ADR-0004。

## 1. 先寫驗收

- [x] 1.1 新增 test_storage_paths.py，覆蓋多 cwd／工作樹同根、顯式絕對 override、路徑缺失／相對／UNC／連結／reparse／ACL 故障固定拒絕；留紅測試原樣輸出。
- [x] 1.2 新增 test_storage_bootstrap.py，覆蓋同金鑰 read-back、獨立 domains、已有資料缺失／錯金鑰不生成、兩階段中斷保留 key、固定 OS 使用者跨根共用生命週期 lock／活躍 gateway 拒絕與 kill 後釋鎖與環境來源優先；留紅測試。
- [x] 1.3 新增 test_vault_persistence.py，覆蓋 SQLite commit／close 故障不回成功、API 合成值經正常停止／kill／重開仍相同；加 migrate 目標存在／壞來源／read-only／中斷／回滾不破壞負例。
- [x] 1.4 新增設定頁故障與操作說明測試，永不把憑證放瀏覽器、DOM／日誌／錯誤不回顯；驗新視圖不把 unavailable 冒充 setup 已成功。

## 2. 實作（前置：會話功能分支堆疊整合與本卡批准）

- [x] 2.1 從最新 origin/dev 更新隔離分支，以 feat/chat-history-persistence 的 bacd6e0 作堆疊開發依賴，兩張卡分別合入 dev；platformdirs 固定依賴、data root 與 ACL 實作使 test_storage_paths.py 全綠。
- [x] 2.2 兩把主密鑰只讀來源與顯式 storage_ops init、lock／read-back／既有密文檢查，使 test_storage_bootstrap.py 全綠，不自動替換 key。
- [x] 2.3 API 寫入耐久確認與顯式 migrate-vault，來源只讀、目的地排他及完整驗證／未完成標記；test_vault_persistence.py 全綠，SQLite schema 不變。
- [x] 2.4 移轉維運、回滾、環境 precedence 與首次設定文件；設定頁驗收全綠，必要規範改 CLAUDE.md 後 make sync-agents。

## 3. 收尾

- [x] 3.1 專用合成 OS／SQLite／Redis／gateway 真棧實錄：關閉、kill、換工作樹、會話原 key 與 API 金鑰可解密；注入故障、舊庫移轉、回滾與零雲端呼叫；附延遲與容量，不碰真實資料。
- [ ] 3.2 S 檔實作雙通道末輪及原開方回驗；負責人實測設定與重開流程，合併態 make gate 全綠後才把 M-077～M-080 改 covered，負責人終審後合入。

3.2 分項紀錄：

- [x] 負責人本卡桌面／窄版設定與重開、不可信儲存提示實測；對話原文「沒問題全部過」，見 verification.md。
- [x] 原紅隊與架構修正定點回驗閉環；兩通道末行 CLEARED。
- [x] 負責人終審：「沒問題了，開pr合入金鑰持久化和make dev預載模型」。
- [ ] 合併態門禁：gate-pr 綠，完整 gate-eval 三項分類品質紅，待負責人明確裁定。
