# 本機持久會話維運

卡 chat-history-persistence，契約 v0.2；資料與備份不得入庫。只發布 127.0.0.1:16379，gateway 不接受遠端 Redis URI。

## 啟用

1. 執行 docker compose -f ops/history-compose.yaml up -d。固定映像、Redis 非 root、移除 capabilities、具名 history-data volume。
2. 停止所有 gateway 後執行 uv run --project services/gateway python -m hybrid_gateway.storage_ops init。以固定使用者生命週期鎖初始化兩把獨立主密鑰，逐份驗證既有資料，保留原金鑰；舊 history_ops init-key 亦委派相同流程。詳見 docs/secure-storage-operations.md。也可由操作者安全配置 HYBRID_HISTORY_MASTER_KEY，勿將值放命令列、備份或入庫。
3. make dev，開啟「會話」頁。原「對話」仍是單則分頁流程。改模型後按「儲存模型」，或在送出時保存當次模型設定。

最多 128 會話，每份 100 輪及 2 MiB 解密 envelope；Redis maxmemory 256 MiB、noeviction，不能保證同時達滿所有限額。標題、模型、訊息、風險與請求狀態整份加密，金鑰不在 volume。缺失／錯金鑰或未知版本固定拒絕，不能重新初始化修復已有資料。

## 冷備份與保留

停止 gateway 後執行 uv run --project services/gateway python -m hybrid_gateway.history_ops backup。核對容器 label，停止 Redis 後複製整份 AOF 含 manifest，記錄映像及 UTC 時間，完成後恢復 Redis；不備份金鑰。失敗備份標示 complete=false，不能用於還原。

預設受管目錄為 OS 使用者本機資料根的 hybrid_agent/history-backups，不隨工作樹切換。備份及 gateway 啟動時清理超過 7 天、有有效 metadata 的 backup-UUID 目錄。拒絕符號連結與未知 metadata，不刪其他目錄；失敗回報，會話服務停止開放。可執行 uv run --project services/gateway python -m hybrid_gateway.history_ops prune 重試，清理成功後重新啟動 gateway 才恢復會話服務。主機停機時不宣稱即時清理，SSD、宿主機快照或操作者另存副本不在物理抹除承諾內。

## 還原與回滾

先停止 gateway 與 Redis；由操作者明確確認「此舊備份可能重現之後已刪除的會話」後才操作。核對 metadata 的 version=1、固定 image、complete=true 及完整 aof 目錄，先保留現有 volume 的冷備份，不覆寫或輸出主密鑰。

用專用新 volume 還原整份 aof 至 /data/appendonlydir，不只複製單一 incr 檔；核對 /data 及還原目錄可由映像內的 redis 使用者讀寫（專用還原探針以 chown redis:redis 驗證），再用相同映像及持久設定啟動，以原金鑰先驗列表與每份 envelope／ID／schema，全部通過後才以 Compose volume override 切換。任何損毀或金鑰缺失都停止，不自動合併 live、不清空重建。保留原 volume 作回滾；未知資料版本拒絕讀取。

刪除後正常讀寫立即不可見，晚到工作不得復活；冷備份仍可能存在至成功清理。started 結果未知不自動重送，新請求需使用者明確操作，外部生成不能撤回或保證零計費。
