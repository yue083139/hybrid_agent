# ADR-0003：本機持久會話與安全上下文

版本：v0.2｜日期：2026-10-10｜狀態：按已批准 v0.2 契約引用方案實作，待實作終審

## 問題與決定

同一會話在重新整理、gateway 重啟後可續聊。訊息由 gateway 持久保存；瀏覽器只有工作副本，模型 ID 偏好仍可保存。不提供跨會話個人記憶、RAG 或自動摘要。

採用固定 Redis 7.4.11 映像、具名 volume、AOF always、noeviction；每份會話加密成單一 envelope，以原密文 CAS 防止多分頁覆寫。同一專用連線以 WAITAOF 確認耐久後才認成功；不自動重試不確定的生成。

會話主密鑰獨立於 API vault，以 HKDF-SHA256 分域後使用 Fernet。金鑰只由環境變數或可信任 OS keyring 提供；顯式初始化限空儲存。已有資料而金鑰缺失時拒絕服務，不重新生成、不刪除資料。

最多取最近 8 個完整成功輪次，含當則與 JSON framing 共 12,000 Unicode 碼位。每則歷史包括助手輸出重新判定，再判定完整角色 JSON；任一步失敗均不得出境（附有效人工覆寫者除外，且先前未出境的輪次不帶出，見 ADR-0005）。只有 egress.dispatch 可呼叫供應商。保留最高風險，將逐則敏感碼位投影至 JSON 並與整體片段合併，驗證覆蓋後一次建立全域遮罩，避免跳脫漏遮罩及跨輪占位符碰撞。

活資料保留至手動刪除、刪除全部或使用者設定的保留期限到期（history-data-controls：不限／30／90／365 天，以最後已定案輪次起算），上限 128 會話、每會話 100 輪及 2 MiB；受管冷備份保留 7 天。刪除禁止完成中的工作復活資料，但不能撤回已送出的外部生成。還原舊備份須明示可能重現已刪會話，不自動還原。匯出為同源下載：遮罩版不含助手回答與本機思考，因回答可能回聲先前輪次的原文，遮罩替換無法證明涵蓋；含原文版須明確確認未加密明文。

修訂註記（卡 history-data-controls，S 檔，主人 @yue083139；負責人 2026-12-09 設定頁立卡「全選」）：原「活資料保留至手動刪除」擴為上段三種結束方式，並新增匯出。刪除全部與到期清掃不動金鑰庫、金鑰環與 `<data_dir>/settings/`；金鑰遺失後刪除全部再初始化，於寫入新金鑰前重置舊保留設定。細節見 openspec/changes/history-data-controls/design.md D1～D11 與 contract-delta.md。

## 證據與代價

Redis 合成探針通過正常重啟、SIGKILL、重建容器、冷備份還原、容量拒絕及磁碟滿不認成功；SQLite WAL/FULL 同樣通過生命週期及容量探針。單筆資料 Redis 容器記憶體 6.863 MiB、磁碟 360 bytes；SQLite 比較容器 8.309 MiB、磁碟 16,384 bytes。不能推算產品容量或效能；SQLite 嵌入式部署可免 sidecar。選 Redis 延續原卡容器方向與 CAS 取捨，不宣稱 SQLite 不可行。

代價包括 sidecar、fsync 延遲、整份會話重寫、列表解密及兩層分類成本。HTTP 中斷後生成可能未知；保存 started 標記後禁止自動重送，使用者須明確以新 request_id 重試。

## 契約與證偽

[契約草案](../../openspec/changes/chat-history-persistence/contract-delta.md)、[逐條決策及證偽](../../openspec/changes/chat-history-persistence/design.md)、[原樣探針](../../openspec/changes/chat-history-persistence/verification.md)。負責人批准本 ADR 與同版本契約後才修改 contracts/ 及產品入口。

產品仍須驗證故障零出境、歷史遮罩、模型隔離、刪除不復活、重試不重複生成及重新整理續聊；探針通過不代表產品完成。回滾保留 volume，未知版本拒絕讀取而非清空。
