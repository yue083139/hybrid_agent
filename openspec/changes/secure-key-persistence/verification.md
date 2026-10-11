# 提案驗證

版本：v0.1；知識時點：2026-10-11。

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
