檔位：S（API 金鑰加密、保管與顯示）
評審閉環否：紅隊及架構實作評審、供應商綁定藥方回驗均 CLEARED；負責人終審待跑。
測試與門禁綠否：make gate 全綠；合併態門禁與負責人終審待跑。

新增 GET /v1/keys、PUT／DELETE /v1/keys/{provider}，支援 OpenAI、Gemini、Anthropic。API 只回設定狀態、末四碼與時間；寫入使用 Fernet 密文，認證 payload 綁定供應商，移植或竄改密文、主密鑰錯配均拒絕讀取。

需求證實：負責人要求介面設置 api_keys 並實作後端。成本沿用已探針的 keyring 25.7.0＋cryptography 50.0.2；真 HTTP 探針完成寫入、行程重啟後列出與刪除，未使用真金鑰。

此 PR 依賴 risk-gate-mvp 的端點與全域來源／422 處理；先以 feat/risk-gate-mvp 為 base，前置合入 dev 後再改 base。

| 決策 | 落點 |
|---|---|
| 環境主密鑰優先、OS 精確白名單、故障不重建 | master_key.py、test_vault_master_key.py |
| 加密寫入與解密模組分開、供應商綁定 | vault.py、vault_secret.py、test_vault_crypto.py |
| 回應與日誌無明文、JSON 限制 | api/keys.py、test_vault_api.py |
| 解密只准 egress 匯入 | 既有架構門禁與變異負例 |

驗證：先行核心測試 2 errors，API 1 failed／6 errors；供應商移植負例修復前 1 failed，修復後通過。make gate：gateway 156 passed、ops 55 passed、前端 1 passed，繁中 0、secrets 0、OpenSpec 7 passed、agents 漂移 0。雙通道定點回驗各 20 passed。

真 HTTP 合成實錄在 probes/results/2026-10-04-vault-endpoint-live.json：同源 PUT 200、GET 200、重啟後 GET 200 configured true、異站 403、DELETE 204 後 configured false。主密鑰與庫只在暫存環境，未存取真 OS 憑證。

Followup 主人 @yue083139：macOS／Linux 無環境未探針，保留既定 503 退路；完整風險評估與真雲端轉接器屬前置及另一張卡，不宣稱本批已通過。

不都綠，紅在負責人終審與合併態門禁未跑，歸因尚未合入。


## 2026-10-05 接線裁定與整合現況

負責人裁定：「16門檻記為follow-up，優先接線前端，API契約審批通過，雲端先實作OPENAI」。舊文提及完整模型門檻阻塞接線的結論，依此新裁定更新；原FAIL數字及實錄完整保留，#16主人@yue083139，不認安全評估PASS。

OpenAI整合另卡#17，Gemini／Anthropic後續卡#18主人@yue083139。整合功能分支feat/openai-web-console已接既有前端、風險鏈與金鑰庫，PR門禁gateway220／ops67／前端21全通過、正式build成功；本機HTTP真Ollama SAFE/LOCAL回答200，分類4B為100% GPU。這些數字是整合功能分支的本地驗收，不代表本PR遠端HEAD或CI已同步。

本機網頁可開啟→設定OpenAI金鑰→測試連線→選模型→送訊息。真OpenAI模型清單與回答待使用者填真金鑰實測；未認綠。推送依規範由負責人執行，agent不git push。合併態全量門禁與負責人終審仍待完成。
