# web-console — 對話與設定介面（v0.3）

檔位：**S**（第二階段涉及金鑰輸入、顯示與錯誤處理，保守取高）｜主人：@yue083139｜狀態：第二階段實作中；契約已批准入庫，沿用第一階段決策並補 design v0.3｜依賴：risk-gate-mvp、api-key-vault 端點實作（真棧驗收仍待完成）。負責人 2026-10-04 原裁「先做不依賴欄位的部分＋另起契約草案」已完成第一階段；本次依「開始實作二階段web-console」推進。

## 首屏決策摘要（決策段兼證偽欄）

1. **Vite＋React＋TypeScript 單頁應用**，正式環境由 gateway 以靜態檔供應於 `/`、開發時 Vite 代理 `/v1` 到 gateway 且**必須設 `changeOrigin: true` 並以 `HYBRID_ALLOWED_ORIGINS` 明確允許固定的 `http://127.0.0.1:5173`**（否則 `Host` 為 Vite 位址，被 `risk-gate-mvp` D11 的 Host 白名單擋成 403；正式環境同源的 `Origin` 已由 D11 預設放行）／代價：多一套 Node 工具鏈／屬取捨：同源部署免 CORS 與跨站問題（呼應 `api-key-vault` D4），生態成熟。套件版本於實作 PR 以 `npm view` 原樣輸出定，不憑記憶寫。
2. **每則訊息都顯示風險徽章、命中類別與實際路由**（如「高危・合約｜本地回答」）／代價：介面較擠／屬取捨：使用者看得到「為什麼這則沒送雲端」，才會信任並調整用法；看不到即會改用其他工具繞過。
3. **介面不含任何判定邏輯**，只呈現 gateway 回傳的欄位（ADR-0001 決策 2）／可證偽：`apps/web/src` 內 `git grep -nE "AKIA|Luhn|身分證"` 零命中（判定字樣只該在 gateway）。
4. **對話紀錄只存在瀏覽器分頁記憶體**，重新整理即清空／代價：無歷史紀錄／屬取捨：落盤即多一處需保護的敏感資料；持久化另立卡 `chat-history-persistence`（S 檔，主人 @yue083139）。
5. **金鑰欄位送出後立即清空，只顯示末四碼**／可證偽：元件測試斷言送出後輸入框值為空、DOM 不含金鑰全文。

**矩陣落點**：新增 M-040（風險徽章、路由與降級可見）、M-041（金鑰送出後不留於 DOM）、M-042（全介面文案繁體中文，由 `gate-zh-hant` 守）。

**merge 三問第三問**：需求證實——負責人 2026-10-03 指定「建一個使用者介面去讓使用者對話、設置 api_keys」。

## 目標

- 對話頁：訊息列表、模型選擇（`target.provider` 含 `ollama`；`provider-adapters` 完成前只列 Ollama）、風險徽章、遮罩片段標示（用 `/v1/chat` 回應的片段位置，`risk-gate-mvp` D10）。路由顯示依 `route` 與 `requested_provider`：選本地 ⇒「本地模型」；選雲端而 `route=LOCAL` ⇒「高危降級・本地回答」；`BLOCK` ⇒「已拒絕」並顯示原因碼對應文案。
- 設定頁：三家金鑰的設定／刪除、狀態（已設定＋末四碼）；高危處置策略與分類模型**唯讀顯示**，取自 `GET /v1/settings`（寫入設定另立卡）。
- `make dev-web`、`make test` 納入前端單元測試、`make gate-pr` 納入前端 lint 與型別檢查。

## 邊界（本卡不做）

登入與多使用者、對話歷史持久化、檔案上傳、串流顯示、深色模式以外的主題、行動版最佳化。

## 驗收

| # | 指令 | 期望輸出 |
|---|---|---|
| 1 | `make test` | 前端段（vitest）末段含 `Tests` 與 `passed` 且無 `failed`；gateway 段末行 `N passed` |
| 2 | `make gate-pr` | 含前端 lint 與型別檢查，0 錯誤 |
| 3 | `test -d apps/web/src && ! git grep -n -e AKIA -e Luhn -e 身分證 -e "[A-Z][12]" -- apps/web/src` | 退出碼 0（目錄存在且零命中；目錄不存在時 `test -d` 先紅，不會空轉判綠） |
| 4 | 負責人實測：貼一段含身分證的文字、一段合約條文 | 前者顯示「敏感・個資｜遮罩後送雲端」，後者顯示「高危・合約｜本地回答」；截圖入 PR |

## 實錄結果

2026-10-04，分支 `feat/web-console`（第一批：不依賴契約欄位的部分）。

**tasks 0.1** `npm view <套件> version`（逐一）：
```
vite 8.3.2
react 19.3.0
react-dom 19.3.0
typescript 7.0.2
@vitejs/plugin-react 6.1.1
vitest 5.0.3
@testing-library/react 16.3.3
@testing-library/jest-dom 7.0.1
@testing-library/user-event 14.6.7
jsdom 30.1.1
eslint 10.12.0
typescript-eslint 8.71.0
@eslint/js 10.0.1
eslint-plugin-react-hooks 7.1.1
@types/react 19.3.0
@types/react-dom 19.3.0
```
`npm view typescript-eslint peerDependencies` ⇒ `"typescript": ">=4.8.4 <6.1.0"`，故 TypeScript 鎖 `6.0.3`（`npm view "typescript@>=6.0.0 <6.1.0" version` 最新）；另依 peer 加 `@testing-library/dom 10.4.2`、`@types/node 24.19.1`、`globals 17.13.0`。全部寫死不帶 `^`。

**驗收 #3** `test -d apps/web/src && ! git grep -n -e AKIA -e Luhn -e 身分證 -e "[A-Z][12]" -- apps/web/src` ⇒ 退出碼 0。

**驗收 #1／#2** `make gate-pr`（退出碼 0）：
```
All checks passed!
All checks passed!
69 passed, 1 warning in 0.55s
28 passed in 2.87s
 Test Files  1 passed (1)
      Tests  1 passed (1)
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 6 passed, 0 failed (6 items)
```
負例：App 的 `aria-pressed` 改成恆為 false ⇒ `Tests  1 failed (1)`；gateway 靜態檔掛載移到路由前 ⇒ `FAILED tests/test_web_static.py::test_api_routes_not_shadowed_by_static_mount`；皆已還原。

第二階段（2026-10-04）：依批准契約完成前端對話、設定與金鑰操作。design D1～D4 均無偏離；提案雙通道已閉環，架構的開發 Origin 發現已補固定埠及明確來源設定並由原通道回驗；實作紅隊與架構均 `CLEARED`。先寫測試跑紅 `12 failed | 1 passed (13)`，實作後 `16 passed (16)`；`make gate` 退出碼 0（gateway 75、ops 55、前端 16），build 退出碼 0。代理探針證明 Host 改寫、Origin 保留。原樣結果見 `probes/results/2026-10-04-web-console-phase2.txt`。真棧、負責人實測與雲端遮罩截圖仍待依賴卡；工具未提供瀏覽器（清單 `[]`），不以元件測試冒充瀏覽器實錄。Followup 主人 @yue083139：在後端與供應商完成後補 tasks 2.6、3.1。

## 最新狀態（2026-10-07）

PR #6／#10 已合併，金鑰庫與三家模型已由 PR #19／#20 接通。負責人後續三家回答與來源呈現實測不涵蓋 tasks 2.6 指定的正式同源及開發代理瀏覽器 PUT／DELETE，亦未取得 tasks 3.1 截圖；兩項保持待辦，本卡不歸檔。主人 @yue083139。
