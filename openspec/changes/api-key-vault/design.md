# api-key-vault — design（v0.1）

知識時點：2026-10-03。

## 決策

### D1 主密鑰：OS 金鑰圈優先，環境變數為退路

啟動時依序：環境變數 `HYBRID_MASTER_KEY` → `keyring` 服務名 `hybrid_agent`、帳號 `master-key` → 皆無則產生新 Fernet 金鑰並寫入 `keyring`。`keyring` 不可用且無環境變數 ⇒ 金鑰庫停用（讀寫端點回 503），**不得**退回明文或把主密鑰寫進同一個資料目錄。

- 證偽欄｜可證偽：`probes/results/2026-10-03-keyring-fernet.txt` 原樣輸出——`backend: keyring.backends.Windows WinVaultKeyring`、`roundtrip_equal: True`、`cleanup_gone: True`；版本 `keyring 25.7.0 cryptography 50.0.2`。macOS／Linux 未探針，實作 PR 需補（tasks 0.1）。

### D2 密文格式：Fernet，存 SQLite

`data/vault.db`（已在 `.gitignore`），表 `api_keys(provider PK, ciphertext, last4, updated_at)`。`last4` 以明文存，供列表不必解密。

- 證偽欄｜可證偽：同一探針 `decrypt_ok: True`、`tamper_rejected: True`、`wrong_key_rejected: True`。屬取捨的部分：Fernet（AES-128-CBC＋HMAC-SHA256）不是最新的 AEAD，但 API 單純、防誤用，單機金鑰庫的威脅模型下足夠。

### D3 明文不出 gateway

API 回應、錯誤訊息、日誌、例外堆疊 MUST NOT 含金鑰全文；pydantic 模型以 `SecretStr` 承載，`repr` 不洩漏。

- 證偽欄｜可證偽：驗收 #2＋日誌擷取測試（寫入一把全 0 假金鑰後擷取全部日誌，斷言不含）。

### D4 管理端點只接受本機來源

gateway 預設只綁 `127.0.0.1`；`/v1/keys*` 另檢查 (a) 連線來源 IP 為迴環、(b) `Host` ∈ {`127.0.0.1:<port>`, `localhost:<port>`}（擋 DNS rebinding）、(c) 有 `Origin` 時必須在 `HYBRID_ALLOWED_ORIGINS`（預設 web 開發位址）；寫入端點只收 `application/json`（迫使瀏覽器跨站請求走預檢）。

- 證偽欄｜屬取捨：MVP 單機單人，不做登入；以「只有本機能碰」換取零帳號系統。代價是本機其他行程仍可呼叫——列為已知殘餘風險，多使用者時另立卡。

## 未決呈裁

無。
