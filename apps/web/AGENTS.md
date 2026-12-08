<!-- 由 ops/sync_agents.py 從 apps/web/CLAUDE.md 產生，勿手改；改來源後執行 make sync-agents -->
# web — 元件規範

- Vite＋React＋TypeScript；套件版本寫死（不用 `^`），升版以 `npm view` 原樣輸出附 PR。測試 vitest＋Testing Library，lint 為 ESLint＋typescript-eslint，型別檢查 `tsc -b --noEmit`。
- **介面不含任何判定邏輯**（ADR-0001 決策 2）：只呈現 gateway 回傳的欄位；`apps/web/src` 內不得出現憑證形狀、Luhn、身分證格式等判定字樣（web-console 驗收 #3）。
- **欄位一律照 `contracts/openapi.yaml`**：不自行命名請求或回應欄位；契約未定義的欄位不得使用。契約落地前，依賴欄位的頁面只放殼層。
- **金鑰欄位送出後立即清空，只顯示 gateway 回傳的末四碼**；金鑰全文不得進 state 以外的任何地方（localStorage、日誌、URL）。
- **原單則對話紀錄只存在分頁記憶體**；已批准 `chat-history-persistence` 的會話訊息由本機 gateway 加密持久保存，瀏覽器僅持有工作副本，不寫 localStorage／IndexedDB。
- **介面偏好鍵**：localStorage 只可存經批准卡定義的介面偏好鍵——鍵名前綴 `hybrid-agent.`、只存非敏感的單一值（不含訊息、標記、規則文字或金鑰），讀到不合法值回預設、儲存不可用時只在本分頁生效。已批准清單（新增偏好鍵的卡在此追加一項，不改通則）：模型 ID `hybrid-agent.model.<provider>`（`cloud-model-tiers`）；標示濃淡 `hybrid-agent.highlight-alpha`（`override-three-choices`）。
- gateway 只供應 `dist/index.html`（於 `/`）與 `dist/assets/*`；**不要放 `public/` 根目錄檔**（如 favicon），放了不會被供應——改放 `src` 由 Vite 打包進 `assets/`。
- 開發時經 Vite 代理 `/v1` 到 gateway，`changeOrigin: true` 不可拿掉（risk-gate-mvp D11 的 Host 白名單）。
- 介面文案全繁體中文（`make gate-zh-hant`）。
