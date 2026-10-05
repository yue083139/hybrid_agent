# web-console — 設計（v0.3）

## 脈絡與目標

第一階段已完成骨架；第二階段按已批准的 `contracts/openapi.yaml` 實作頁面。涉及金鑰顯示與輸入清除，保守升為 S 檔，雙通道評審；不改契約與 gateway 的判定、出境或金鑰庫。

## 決策與證偽

- D1：所有請求使用固定同源 `/v1/*` 路徑，POST 對話只含當則 `message` 與 `target`。只列 Ollama，模型 ID 由使用者輸入，預填現有本地分類探針使用的 `qwen3:14b`；不推斷雲端可用性。屬取捨：供應商卡尚未完成，不引入新列模型端點。證偽：元件測試核對請求 URL 與完整本體。
- D2：對話紀錄留在 App 記憶體，切換頁面保留、重新掛載清空；回應及原文用 React 文字呈現，不插入 HTML。片段只按 gateway 的 Unicode 碼位位置標示，使用 `Array.from`，不在介面判定內容。證偽：emoji 前綴、重疊片段、切頁與重新掛載測試。
- D3：金鑰以 password 受控輸入；提交時立即清空，失敗也不恢復；切離設定頁即卸載輸入。PUT 本體只含 `api_key`，回應經允許清單驗證後只保留 provider／configured／last4／updated_at，末四碼長度必須不超過四。錯誤只按狀態與允許的 code 轉固定文案，不顯示原樣錯誤、例外或未知鍵。證偽：延遲、失敗、畸形狀態與惡意回應測試。
- D4：對話送出中禁重送，金鑰每列操作互斥；載入失敗提供重試。設定唯讀顯示 `high_risk_action` 與 `classifier_model`。屬取捨：不增加設定寫入 API。證偽：載入重試、刪除、連點送出測試。

## 對標與知識時點

D1 開發來源補充：Vite 綁 `127.0.0.1:5173` 並設 `strictPort: true`；起 gateway 的終端機明確設 `HYBRID_ALLOWED_ORIGINS=http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:5173`（PowerShell 指令見 apps/web/README.md）。代理保留 Origin，不改寫安全來源。證偽：帶開發 Origin 的代理探針記錄 Host 與 Origin；後端未完成前不認真棧綠。

2026-10-04 對標 [OWASP HTML5 Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html)：敏感資料不放 Web Storage。採用更窄的分頁記憶體方案，連 sessionStorage 也不用。既有 React／Vite 版本與測試環境沿用第一階段實錄，不新增第三方依賴。

## 驗收矩陣

M-040：風險、類別、路由、拒絕原因、碼位片段與逐則請求；M-041：金鑰立即清空、末四碼、錯誤不洩漏；M-042：繁體文案。落點為 `apps/web/src/*.test.tsx` 與 `make gate`。

## 風險、部署與未決事項

gateway 端點尚未實作 → 合成回應只證明前端行為，tasks 2.6 真棧與 3.1 負責人實測保持未完成。部署沿用 Vite 建置與 gateway 靜態供應，可回退上一版前端。無新增外部 API、migration 或未決設計。
