# api-key-vault — 雲端 API 金鑰的加密保管（v0.2）

檔位：**S**（憑證加密、保管、顯示）｜主人：@yue083139｜狀態：提案與實作回驗閉環，PR #19 整合交付，已歸檔（2026-10-07）｜依賴：`risk-gate-mvp` 的 `contracts/openapi.yaml` v0.1（本卡在其上加 `/v1/keys`）、全域來源檢查（該卡 D11）與 422 處理器（D12）

## 首屏決策摘要

1. **主密鑰放 OS 金鑰圈（後端白名單）、密文放本機 SQLite**：選了 `keyring`＋Fernet；後端暫時故障時停用而非重新產生主密鑰／代價：無桌面金鑰圈的 Linux 伺服器要退回環境變數／可被探針證偽（本機已跑，見 design D1）。
2. **金鑰明文永不出 gateway**：API 只回 `configured`、末四碼、更新時間／代價：使用者無法在介面上「看一眼」完整金鑰，只能重貼／可被 API 回應與日誌擷取測試證偽。
3. **解密只在出境咽喉點**：`/v1/keys` 用的模組只能寫不能解密，解密模組只准 `egress` 匯入／代價：多一個模組／可被架構測試證偽。來源檢查與 422 不回顯沿用 `risk-gate-mvp` 全域實作。

**矩陣落點**：新增 M-020（金鑰不回顯）、M-021（密文竄改即拒）、M-022（主密鑰後端白名單與故障不重建）、M-023（日誌不含金鑰）。

**merge 三問第三問**：需求證實——負責人 2026-10-03 立案明訂「建一個使用者介面去讓使用者……設置 api_keys（gpt、gemini、claude 等）」；金鑰若以明文存放，本專案「防資料外洩」的前提自相矛盾。

## 目標

- `PUT /v1/keys/{provider}`（寫入或覆蓋）、`GET /v1/keys`（列出狀態）、`DELETE /v1/keys/{provider}`；provider ∈ `openai`、`gemini`、`anthropic`。
- 加密儲存、主密鑰取得與首次產生、密文竄改偵測。
- 解密取明文的 `vault_secret.get_secret(provider)`，只准 `egress` 匯入（design D2）。

## 邊界（本卡不做）

- 「測試連線」按鈕（需呼叫供應商 API，屬 `provider-adapters`）；多使用者與登入；金鑰輪替排程；匯出／備份。

## 驗收

| # | 指令 | 期望輸出 |
|---|---|---|
| 1 | `make test` | 末行 `N passed`、0 failed |
| 2 | `cd services/gateway && uv run pytest -q tests/test_vault_api.py` | 寫入後 `GET /v1/keys` 回應本體不含金鑰全文、只含末四碼；passed |
| 3 | `cd services/gateway && uv run pytest -q tests/test_vault_crypto.py` | 竄改密文 ⇒ 讀取拋出可辨識錯誤且不回傳明文；換主密鑰 ⇒ 同；passed |
| 4 | `cd services/gateway && uv run pytest -q tests/test_vault_master_key.py` | 非白名單後端 ⇒ 503；後端讀取拋例外 ⇒ 503 且未寫入新主密鑰；passed |
| 5 | `make gate-secrets` | `0 findings`（測試夾具一律全 0 假金鑰） |
| 6 | `cd services/gateway && uv run pytest -q tests/test_vault_api.py -k invalid_input` | `PUT /v1/keys/openai` 送錯欄位名，422 回應不含所送金鑰；passed |

## 實錄結果

2026-10-04：主密鑰與加密驗收先行 `2 errors`（模組不存在），金鑰端點先行 `1 failed, 6 errors`（404 與缺少注入介面）。實作後 gateway `155 passed, 1 warning in 2.41s`。OS 後端均為合成替身，未存取真實主密鑰；macOS／Linux 無環境，未探針且保留 503 退路。依賴採已探針版本 `keyring==25.7.0`、`cryptography==50.0.2`。

訂正引用全集已查：本卡 422 驗收移入 `test_vault_api.py`；`risk-gate-mvp` 的原計畫測試名稱有意不在本 PR 修改，該卡既有端點驗收在 `test_risk_endpoints.py`。

修復後 `make gate` 退出碼 0：gateway `156 passed, 1 warning in 2.04s`、ops `55 passed in 4.78s`、前端 `1 passed`；繁中 `0 處簡體字`、secrets `0 findings`、OpenSpec `7 passed, 0 failed`、agents `0 處漂移`。依賴安裝稽核 `found 0 vulnerabilities`。

真 HTTP 合成實錄 `probes/results/2026-10-04-vault-endpoint-live.json`：同源 PUT 200、GET 200、行程重啟後 GET 200 且 configured true、異站 Origin 403、DELETE 204 後 configured false。SQLite 連線明確關閉，暫存庫於探針結束清理；未動真 OS 金鑰。

實作評審：紅隊初審 CLEARED；架構提出跨供應商密文移植重要問題，主 agent 複核 `1 failed, 3 deselected` 後以 D2 供應商綁定修復；原架構及紅隊回驗均 `20 passed, 1 warning`、`CLEARED`。負責人終審與合併態門禁待執行。

## 最新狀態（2026-10-07）

PR [#12](https://github.com/yue083139/hybrid_agent/pull/12) 為 CLOSED；其 head `2b758565d48dc694f498d20983095f9fcd2360f5` 已完整包含於 PR [#19](https://github.com/yue083139/hybrid_agent/pull/19) 的合併提交。`git merge-base --is-ancestor <head> 3ec269b` 退出 0；負責人裁「19可合，看一下前面的pr有沒有需要關閉或修改的」。金鑰庫交付已完成，macOS／Linux 未探針的歷史限制與 503 退路保留。

本卡按已批准的交付範圍歸檔；前文為各階段歷史實錄，未跑與 FAIL 不回填為 PASS。
