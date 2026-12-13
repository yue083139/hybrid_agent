# 本機安全金鑰持久化維運

卡 secure-key-persistence，S 檔，ADR-0004 v0.2。API 金鑰仍是 Fernet 密文 SQLite；會話仍是獨立主密鑰加密 Redis。主密鑰由受信任 OS keyring 保管，不保存到瀏覽器或備份。

## 首次設定

先停止所有工作樹的 gateway，啟動既有會話 Redis：

```powershell
docker compose -f ops/history-compose.yaml up -d
uv run --project services/gateway python -m hybrid_gateway.storage_ops init
make dev
```

只認 STORAGE_OPERATION_OK。STORAGE_OPERATION_FAILED 代表未確認完成，保留原資料與 OS 憑證，排除故障後重試；不以刪除 key 解決。有密文但無相符 key 時拒絕初始化。若第一把寫入後第二把失敗，第一把會保留供重試，不更換它。

Windows 使用本機持久 persist=2，不跨機漫遊。既有 key 以原值重新保存並讀回確認。OS 使用者與管理員仍在信任邊界；不能宣稱抵抗同帳號惡意程序或硬體斷電。

## 固定位置與來源優先

預設 platformdirs 使用者本機 hybrid_agent 資料根，內含 vault.db 與 history-backups；cwd 與工作樹不影響位置。Redis live volume 不更換。

HYBRID_DATA_DIR 可指定專用絕對資料根。HYBRID_VAULT_PATH、HYBRID_HISTORY_BACKUPS_PATH 的絕對值優先覆寫各子路徑；相對、網路、連結及 reparse 路徑拒絕。只限制新建專用目錄，既有目錄權限不合即拒絕，不修改其祖先。

HYBRID_MASTER_KEY、HYBRID_HISTORY_MASTER_KEY 明確存在時優先於 OS；值無效即拒絕，不回退其他來源。若需要 import，透過安全程序環境配置，初始化先解密既有資料驗證再保存到 OS；不得將值放命令列、repo、明文設定或輸出。正常啟動只讀 key，不自動建立空金鑰庫；必須先初始化或移轉。

固定 profile/locks/key-lifecycle.lock 不隨上述 override 改變。新版 gateway 整個生命週期持鎖，同帳號只能一個服務使用金鑰與會話；另一個仍有 healthz，但憑證與會話固定不可用。程序退出由 OS 釋鎖，不刪鎖檔。初始化與移轉另檢查舊版程序及埠，無法證明停寫就拒絕。

## 舊 API 庫移轉與回滾

先停止所有 gateway，保留原密文及 OS key，選定一份原庫，勿自動合併多份來源。未設定來源不能推斷資料已遺失。將下例來源換成操作者確認的絕對路徑：

```powershell
uv run --project services/gateway python -m hybrid_gateway.storage_ops migrate-vault --source C:/確認的舊專案/data/vault.db
```

目標 vault.db 必須不存在。來源以 SQLite read-only backup 讀取，驗 integrity、原 schema 及每份密文；目標同檔案系統暫存同步後以排他 hard link 發佈。完成標記耐久保存後才移除未完成標記。失敗不刪來源、不更換主密鑰、不覆寫既有目標。

有 vault.db.migration-incomplete 時金鑰庫與會話停用，不能直接刪標記假裝成功；設定檔不在移轉範圍，高危處置等設定照常讀寫（storage-isolation）。先保持停寫並由操作者回滾：明確設定 HYBRID_VAULT_PATH 為原庫的絕對路徑，HYBRID_HISTORY_BACKUPS_PATH 為原專用備份路徑；原目錄須符合專用權限要求。保留未完成目標供診斷，不自動清空它。需要重新移轉時改用另一個全新的專用 HYBRID_DATA_DIR，仍保留原庫與 key。

來源目錄若有升版備份（見下節「升版備份」），`migrate-vault` 不搬它們，完成後只印出檔名（`VAULT_BACKUP_NOT_MIGRATED <檔名>`）；確認新位置可用後依下節刪除。

每次 API 寫入／刪除以 synchronous=FULL transaction、commit 及 close 後才回成功，會話仍以原 WAITAOF 確認；未獲成功回覆的操作不宣稱已保存。

## 升版備份

金鑰庫版本 2（custom-instructions）新增加密的 `custom_instructions` 表。gateway 啟動時若金鑰庫還是版本 0 或 1，升版前先以 SQLite online backup 在同目錄新建 `vault.db.pre-v2-<UTC 時間戳>`（例：`vault.db.pre-v2-20261209T080000Z`），驗證備份可讀且為原版本後才升版；備份失敗就不升版、金鑰庫判不可用。每次升版都新建，不沿用既有備份。升版成功時啟動日誌固定一行：

```
vault upgraded to v2; old-version backup retained, delete after verification: backup=<備份路徑>
```

備份只在啟動日誌與本文件提示，設定頁與 HTTP API 都不揭露。版本號只升不降：舊版 gateway 讀到版本 2 的庫會判竄改而不可用，降版只能先停服務、再以該備份取代 `vault.db`（升版後新增的金鑰、名單與自訂指示會一併回到升版前）。

備份含舊金鑰密文，確認新版正常後刪除；刪除或更換 API 金鑰、懷疑外洩時，也要一併刪除備份。刪除指令只接受同目錄、名稱完全符合 `vault.db.pre-v2-<8 位日期>T<6 位時間>Z` 的檔，其他名稱一律拒絕且不碰任何檔：

```powershell
uv run --project services/gateway python -m hybrid_gateway.storage_ops delete-vault-backup --name vault.db.pre-v2-20261209T080000Z
```

## 檔案權限與備份故障

金鑰庫檔案及 SQLite 附屬檔案每次開啟均驗擁有者與權限；既有寬鬆檔案拒絕使用，不自動修正。Windows 只允許本使用者、SYSTEM 與 Administrators；POSIX 目錄 0700、檔案 0600。冷備份入口與複製後的專用副本樹採相同權限檢查，驗證完成才標示 complete。

Redis 為空但備份根尚有資料時，缺失會話主密鑰仍拒絕初始化，不生成替代金鑰。備份 metadata 不可驗證會使會話回 HISTORY_UNAVAILABLE；正常的 API 金鑰庫仍可使用。保留備份與既有 OS 金鑰，再按固定錯誤排查。
