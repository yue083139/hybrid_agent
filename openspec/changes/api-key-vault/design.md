# api-key-vault — design（v0.2）

知識時點：2026-10-03。**v0.2 改稿來由**：提案輪紅隊與架構評審，對照見文末。

## 決策

### D1 主密鑰：環境變數 → OS 金鑰圈（後端白名單）→ 首次產生

啟動時依序：環境變數 `HYBRID_MASTER_KEY` → `keyring` 服務名 `hybrid_agent`、帳號 `master-key`。

- `keyring` 後端**只接受白名單**：`keyring.backends.Windows.WinVaultKeyring`、`keyring.backends.macOS.Keyring`、`keyring.backends.SecretService.Keyring`；其餘（含 `keyrings.alt` 的明文檔案後端、`fail.Keyring`）一律視為「不可用」。
- 讀取**回傳 `None`（確定不存在）且後端在白名單** ⇒ 產生新 Fernet 金鑰並寫入；讀取**拋例外**（後端暫時故障）⇒ 金鑰庫停用、端點回 503，**不得產生新主密鑰**（否則覆蓋舊主密鑰會讓已存金鑰全部解不開）。
- 無可用來源 ⇒ 金鑰庫停用（503），不得退回明文或把主密鑰寫進資料目錄。

- 證偽欄｜可證偽：`probes/results/2026-10-03-keyring-fernet.txt` 原樣輸出——`backend: keyring.backends.Windows WinVaultKeyring`、`roundtrip_equal: True`、`cleanup_gone: True`；版本 `keyring 25.7.0 cryptography 50.0.2`。macOS／Linux 未探針，實作 PR 補（tasks 0.1）；後端白名單與「例外 ≠ 不存在」以單元測試替身後端驗。

### D2 儲存：Fernet 密文存 SQLite；寫入與讀出分屬兩模組

`data/vault.db`（已在 `.gitignore`），表 `api_keys(provider PK, ciphertext, last4, updated_at)`，`last4` 明文存供列表。模組切分：`hybrid_gateway.vault`（加密寫入、刪除、列表，**不提供解密**）供 `/v1/keys` 使用；`hybrid_gateway.vault_secret`（解密取明文）**只准 `egress` 匯入**，由 `risk-gate-mvp` 架構測試守（該卡 D10）。

- 證偽欄｜可證偽：同一探針 `decrypt_ok: True`、`tamper_rejected: True`、`wrong_key_rejected: True`。屬取捨部分：Fernet（AES-128-CBC＋HMAC-SHA256）非最新 AEAD，但 API 單純、防誤用，單機威脅模型足夠。

實作評審補正：加密 payload 為嚴格 `{version: 1, provider, api_key}`，解密後核對版本、供應商與金鑰格式，防有效密文跨供應商移植。資料表與 API 契約不變，尚未發佈，不支援本次開發中未綁供應商的密文。永久負例 `test_ciphertext_cannot_be_transplanted_between_providers` 修復前 `1 failed, 3 deselected`，移植後必須拒絕。

對標來源（2026-10-04 查閱）：[Fernet 官方文件](https://cryptography.io/en/latest/fernet/) 的驗證式解密與 [keyring 官方文件](https://keyring.readthedocs.io/en/latest/) 的 OS 後端；裁剪為單機 SQLite＋精確白名單，不採第三方明文後端或輪替功能。倉外行為已先由 D1／D2 探針確認。

### D3 明文不出 gateway

API 回應、錯誤訊息、日誌、例外堆疊 MUST NOT 含金鑰全文；pydantic 以 `SecretStr` 承載；**422 不回顯請求本體沿用 `risk-gate-mvp` D12 的全域處理器**（FastAPI 預設會把整個本體放進 `input`，`SecretStr` 擋不住，因為欄位名錯時值根本沒進模型）。

- 證偽欄｜可證偽：驗收 #2、#6＋日誌擷取測試。

### D4 來源限制沿用全域中介層

本機來源檢查（迴環 IP、Host 白名單、Origin 白名單）由 `risk-gate-mvp` D11 對全 `/v1/*` 實作，本卡不另做一份；本卡只加：寫入端點只收 `application/json`（迫使瀏覽器跨站請求走預檢）。

- 證偽欄｜屬取捨：MVP 單機單人，不做登入；本機其他行程仍可呼叫，列為已知殘餘風險，多使用者時另立卡。

## 未決呈裁

無。

## v0.1 → v0.2 對照

| 發現（來源） | 落點 |
|---|---|
| 422 回顯金鑰（紅隊，主 agent 複核屬實） | D3 |
| 來源檢查只在 `/v1/keys`、Origin 預設漏 gateway 自身（紅隊、架構、web-console 架構） | D4 改沿用全域 D11 |
| `get_secret` 咽喉點約束不可機械判（架構） | D2 兩模組切分 |
| keyring 明文後端、故障時覆蓋主密鑰（紅隊） | D1 白名單與「例外 ≠ 不存在」 |
