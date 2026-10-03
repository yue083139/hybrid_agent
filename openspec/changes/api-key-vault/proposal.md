# api-key-vault — 雲端 API 金鑰的加密保管（v0.1）

檔位：**S**（憑證加密、保管、顯示）｜主人：@yue083139｜狀態：提案待評審｜依賴：`risk-gate-mvp` 的 `contracts/openapi.yaml` v0.1（本卡在其上加 `/v1/keys`）

## 首屏決策摘要

1. **主密鑰放 OS 金鑰圈、密文放本機 SQLite**：選了 `keyring`（Windows 憑證管理員／macOS 鑰匙圈）＋Fernet／代價：無桌面金鑰圈的 Linux 伺服器要退回環境變數／可被探針證偽（本機已跑，見 design D1）。
2. **金鑰明文永不出 gateway**：API 只回 `configured`、末四碼、更新時間／代價：使用者無法在介面上「看一眼」完整金鑰，只能重貼／可被 API 回應與日誌擷取測試證偽。
3. **管理端點只接受本機來源**：檢查連線來源為迴環位址、`Host` 標頭為 `127.0.0.1`／`localhost`、`Origin` 在白名單／代價：無法遠端管理／可被偽造 `Host`、`Origin` 的負例測試證偽。

**矩陣落點**：新增 M-020（金鑰不回顯）、M-021（密文竄改即拒）、M-022（非本機來源拒絕）、M-023（日誌不含金鑰）。

**merge 三問第三問**：需求證實——負責人 2026-10-03 立案明訂「建一個使用者介面去讓使用者……設置 api_keys（gpt、gemini、claude 等）」；金鑰若以明文存放，本專案「防資料外洩」的前提自相矛盾。

## 目標

- `PUT /v1/keys/{provider}`（寫入或覆蓋）、`GET /v1/keys`（列出狀態）、`DELETE /v1/keys/{provider}`；provider ∈ `openai`、`gemini`、`anthropic`。
- 加密儲存、主密鑰取得與首次產生、密文竄改偵測。
- 轉接器取金鑰的內部介面 `vault.get_secret(provider)`，只在 `egress` 路徑可呼叫。

## 邊界（本卡不做）

- 「測試連線」按鈕（需呼叫供應商 API，屬 `provider-adapters`）；多使用者與登入；金鑰輪替排程；匯出／備份。

## 驗收

| # | 指令 | 期望輸出 |
|---|---|---|
| 1 | `make test` | 末行 `N passed`、0 failed |
| 2 | `cd services/gateway && uv run pytest -q tests/test_vault_api.py` | 寫入後 `GET /v1/keys` 回應本體不含金鑰全文、只含末四碼；passed |
| 3 | `cd services/gateway && uv run pytest -q tests/test_vault_crypto.py` | 竄改密文 ⇒ 讀取拋出可辨識錯誤且不回傳明文；換主密鑰 ⇒ 同；passed |
| 4 | `cd services/gateway && uv run pytest -q tests/test_vault_origin.py` | 非迴環來源、偽造 `Host`、白名單外 `Origin` 三種請求皆回 403；passed |
| 5 | `make gate-secrets` | `0 findings`（測試夾具一律全 0 假金鑰） |

## 實錄結果

（完成時追加）
