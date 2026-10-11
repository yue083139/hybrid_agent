# 提案驗證

版本：v0.2；知識時點：2026-10-11。

## 本機診斷（只輸出存在性與筆數，不輸出金鑰）

執行 feature chat-history-persistence 的 Python：keyring.get_keyring() 類型、兩個固定服務名 get_password 的 is not None；GET /v1/keys 與 /v1/conversations；SQLite mode=ro SELECT COUNT(*) FROM api_keys。原樣摘要：

~~~text
backend=keyring.backends.Windows.WinVaultKeyring
vault_master_present=True
history_master_present=False
keys_http=200
keys_configured_count=0
conversation_code=HISTORY_KEY_UNAVAILABLE
vault=C:\workspace\hybrid_agent\data\vault.db exists=True row_count=3
vault=C:\workspace\hybrid_agent\.uv-cache\dev-runtime\data\vault.db exists=False row_count=None
vault=C:\workspace\hybrid_agent\.worktrees\chat-history-persistence\data\vault.db exists=True row_count=0
keyring_version=25.7.0
~~~

這只證明路徑分裂及未初始化；沒證明強制停止曾丟失已確認的資料。既有三筆紀錄只讀計數，未解密、未移轉、未修改正式 OS 憑證；目前服務仍從 chat-history-persistence 運行。

## 第三方對標

[Microsoft CREDENTIAL 持久化口徑](https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentiala)：本機持久與 session／enterprise 區分。取本機持久，不加跨機漫遊承諾。
[keyring 官方文件](https://keyring.readthedocs.io/en/stable/)：使用系統金鑰服務；沿用受信任後端，拒絕明文第三方後端。
[platformdirs 官方 API](https://platformdirs.readthedocs.io/en/stable/api.html)：選使用者資料目錄與 roaming=False；固定版 4.4.0 已實跑。

## 合成原樣探針

先在 .tmp/probe-deps 安裝 platformdirs==4.4.0，PYTHONPATH 指該目錄，使用前卡可用 Python，不改產品依賴。首次探針誤用外部 win32cred 模組：passed=false、ModuleNotFoundError、cleanup=passed；訂正為 keyring.backends.Windows 自帶綁定後重跑。

指令：python -B probes/secure_key_persistence_probe.py --output probes/results/2026-10-11-secure-key-persistence.json。
原樣輸出見該 JSON：所有 checks=true、passed=true、cleanup=passed；包含 OS 雙主密鑰與既有 Vault 合成 API 密文在另一程序、另一 cwd 重開解密，磁碟無明文與錯金鑰拒絕。

負例：同指令增加 --corrupt-cipher，原樣輸出見 2026-10-11-secure-key-persistence-negative.json：checks={}、passed=false、failure_type=CalledProcessError、cleanup=passed；negative_exit=1 (expected)。

ACL：執行 probes/secure_key_directory_acl_probe.ps1，原樣 JSON protected_acl=true、principals_match=true、passed=true；只改 .tmp 下隨機合成目錄並清理，無原父目錄權限變更。真 OS 登出、換帳號、斷電、Linux ACL 與完整產品重開尚未實測，不能冒認產品 covered。

## 准入與範圍

四件套、ADR 草案與 M-077～M-080 同批；正式規格、contracts/、migration、產品原碼、真實 .env、記憶檔與既有憑證有意不改。後續實作不能私自沿用前卡 gate-eval 放行。提案雙通道與負責人批准待完成；本輪不是部署修復。

移轉探針補驗：sqlite_backup_integrity=true、atomic_publish_preserves_ciphertext=true、existing_destination_not_overwritten=true；合成九項 checks=true、passed=true、cleanup=passed。SQLite 初次探針未明確關閉來源連線，Windows TemporaryDirectory 清理報 PermissionError，當次 passed=false；改用 closing 關閉兩連線後重跑通過。先前失敗的專用 Temp 密文殘留未宣稱已刪除，OS 合成憑證已刪除且不含正式資料。

v0.2 自檢補正：不同資料根仍共用 OS key 名稱，鎖必須固定在 OS 使用者 profile，而非可覆寫資料根；新版 gateway 也持有相同生命週期鎖，杜絕檢查停寫後又啟動的競態。key_lifecycle_lock_probe.py 兩程序不同 cwd 共用鎖，原樣 other_data_root_cannot_initialize_concurrently=true、kill_releases_lock=true、passed=true、cleanup=passed。原 v0.1 派單及受評 commit 34c273b 保留快照。

提案 v0.1 評審：紅隊 CLEARED；架構 NOT CLEARED(1B/0M/0m)，阻斷在可覆寫資料根的鎖無法保護共用 OS 金鑰。v0.2 已明定固定 profile lifecycle lock，維運與正常 gateway 共用，並補跨根／kill 探針和永久驗收任務；待原通道定點回驗。紅隊隔離登入無 Credential Manager session，OS 正／負探針皆在 CredWrite 提前失敗（WinError 1312），未冒認其 OS 探針通過；主會話實跑九項正例與損毀負例仍有效。紅隊另驗 18 passed in 46.86s、故障零出境 36 passed in 13.77s；主會話既有 crypto／master 11 passed in 0.67s。紅隊 Temp worktree 清理報 Directory not empty，未宣稱完全清理。

鎖範圍永久原型負例：key_lifecycle_lock_probe.py --split-lock → other_data_root_cannot_initialize_concurrently=false、passed=false、cleanup=passed，split_lock_negative_exit=1 (expected)。正確共享鎖的同次正例兩項 true、passed=true。原型不冒稱產品已有 lifecycle lock。

## v0.2 提案閉環

proposal-recheck-red.review-red.md：CLEARED；proposal-recheck-arch.review-arch.md：CLEARED。兩原通道各實跑共享鎖正例退出 0、分裂鎖負例退出 1，確認原藥方閉環，沒有再開全卡掃。

門禁原樣摘要：

~~~text
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 14 passed, 0 failed (14 items)
gate-agents: 0 處漂移
All checks passed!
Progress: 4/4 artifacts complete
~~~

本輪只完成任務卡／探針／評審，未實作或部署；tasks0.3 因負責人批准仍未完成，實作前還需 chat-history-persistence 合入。產品 make gate、停止重開、移轉與負責人實測未跑，M-077～M-080 維持 uncovered。沒有推送、合入、初始化或移轉正式憑證。

## 實作授權與依賴

2026-10-11 負責人明確指示「開始實做」，採用 v0.2 與 ADR-0004。本卡從 origin/dev 3eaa062 開分支，整合會話功能分支 bacd6e0 作開發依賴；未合入或推送 dev。舊提案派單中的「待批准」保留為歷史實錄。
