# web-console — tasks（v0.2）

- [x] 0.1 `npm view vite version`、`npm view react version` 原樣輸出入 PR，鎖版本（實錄見 proposal；TypeScript 因 typescript-eslint peer `<6.1.0` 鎖 6.0.3 而非最新 7.0.2）
- [x] 1.1 `eval/acceptance/matrix.yaml` 新增 M-040～M-042
- [ ] 1.2 **待契約**（`contracts/openapi.yaml` 未落地，負責人 2026-10-04 裁：先做不依賴欄位部分＋另起契約草案）先寫失敗的元件測試：風險徽章各等級文案、路由三種顯示（本地模型／高危降級／已拒絕）、金鑰送出後清空、末四碼顯示
- [x] 2.1 `apps/web` 骨架（Vite＋React＋TS）、`apps/web/CLAUDE.md` 元件規範
- [ ] 2.2 **待契約** 對話頁（目前僅殼層）
- [ ] 2.3 **待契約** 設定頁（目前僅殼層）
- [x] 2.4 gateway 供應靜態檔；`make dev-web`（Vite 代理 `changeOrigin: true`）；`make test`／`make gate-pr` 納入前端
- [x] 2.5 CI 加 Node 步驟
- [ ] 2.6 **待 `api-key-vault` 實作 `/v1/keys*`** 真瀏覽器實錄：正式同源下設定頁 PUT／DELETE 金鑰非 403、開發代理下同（補 web-console 架構評審發現 1 的未實跑部分）
- [ ] 3.1 負責人實測截圖（驗收 #4）；`make gate-pr` 原樣輸出入 proposal「實錄結果」
