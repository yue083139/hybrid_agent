# 設定頁「介面」偏好 v1.0

檔位：B（使用者可感知的介面行為；純瀏覽器端，不碰出境、憑證、風險口徑，不改 `contracts/`）；主人：@yue083139；狀態：實作完成；評審閉環：提案輪架構 NOT CLEARED（0B/1M/1m）→ 藥方已回改提案與實作；實作輪對抗 CLEARED（m2 已回改）。程序偏離：實作提交 fc987cc 早於提案輪評審。
負責人 2026-12-09 原話：「增加設定頁面可設定的各項常用功能 可另立卡 參考openai claude gemini的介面…或參考開源harness」；勾選本卡七項；「一次全部做完 全部批准」。批准範圍＝本卡提案定稿版的規格差異與照「我傾向」的未決。
1. 選了七項偏好存 localStorage 單一鍵 `hybrid-agent.ui-preferences`（JSON、逐欄白名單、越界該欄回預設、解析失敗或超長全回預設）／代價是多一個瀏覽器鍵、須改 `apps/web/CLAUDE.md` 為「介面偏好鍵」通則／可被 `uiPreferences.test.ts`「寫入越界值或壞 JSON 後讀回非預設、或拋例外」證偽。
2. 選了預設值一律等於現況（思考收合、深色、中字級、Ctrl+Enter 送出、不自動捲動、程式碼換行、會話欄展開）／代價是「跟隨系統」不是預設／可被既有 vitest 全數不改仍綠、與「無鍵時畫面屬性等於現況」測試證偽。
3. 選了以 CSS 變數重寫 `App.css` 配色、另配淺色一套，深淺兩套所有文字／底色組合對比 ≥ 4.5:1 由測試從 `App.css` 解析計算／代價是全檔改用變數、與 override-three-choices 改標示色時衝突要後合者解／可被 `themeContrast.test.ts` 任一組合 < 4.5 判紅（負例 `#777` 對 `#fff`＝4.478 必紅）。
4. 選了 Enter 類送出鍵在 `isComposing` 或 `keyCode 229` 時一律不送出，送出經 `form.requestSubmit()` 走與按鈕相同的驗證與停用判斷／代價是真輸入法行為只能負責人實測／可被 `SendKey.test.tsx` 組字中 Enter 觸發送出證偽。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-120（儲存白名單）、M-121（七項行為）、M-122（淺色對比）、M-123（組字不送出）。

## Why

需求來源：負責人 2026-12-09 原話（上）與對標研究 `docs/reviews/settings-page-benchmark.md`（commit 8daded7）第 2 節判為「適用、B、瀏覽器」的項目。七項除思考預設展開外皆為推得需求；負責人已勾選，視同證實。現況：設定頁只有目前設定、供應商金鑰、出境名單；思考區塊固定收合（`apps/web/src/ChatResult.tsx:16`「{result.thinking && <details className="thinking">」）、配色只有深色（`apps/web/src/App.css:1`「:root { font-family」）、會話欄固定預設展開（`apps/web/src/Conversations.tsx:14`「const [open,setOpen]=useState(true)」）、輸入框無鍵盤送出。

## What Changes

- 新增 `apps/web/src/uiPreferences.ts`：讀寫單一鍵、逐欄白名單、儲存不可用時只在本分頁生效；以 `useSyncExternalStore` 供各元件訂閱。
- `SettingsPage` 新增「介面」區塊（置於「目前設定」之後）：七項控制與「還原預設」，變更即時生效。
- `App` 把主題、字級、程式碼換行寫到 `<html>` 的 `data-theme`／`data-font-size`／`data-code-wrap`；「跟隨系統」以 `matchMedia('(prefers-color-scheme: light)')` 解析並監聽變化。
- `App.css` 配色改 CSS 變數，新增 `:root[data-theme="light"]` 一套。
- `ChatResult`：思考區塊依偏好決定初始展開；回答中以三個反引號圍起的區段改以 `<pre class="code-block">` 純文字呈現（不解析 HTML／Markdown），換行與否依偏好。
- 單則對話與會話頁輸入框：依偏好以 Enter 或 Ctrl／⌘+Enter 送出，組字中不送出；收到回答時依偏好捲到最新一則。
- `Conversations` 會話欄初始展開依偏好。
- 規格差異：`web-console` 新增兩條要求（介面偏好鍵通則、介面偏好行為）；`apps/web/CLAUDE.md` 對應條文改為通則並跑 `make sync-agents`。
- 契約差異：無。

## Capabilities

### New Capabilities
無。

### Modified Capabilities
- `web-console`：新增「介面偏好鍵通則」與「介面偏好」兩條要求；既有「逐則同源請求與分頁記憶體」不改。

## Impact

`apps/web/src/{uiPreferences.ts,App.tsx,App.css,ChatResult.tsx,Conversations.tsx,SettingsPage.tsx}`、新測試、`apps/web/vite.config.ts`（vitest 對 `App.css` 開 CSS 處理，否則 `?raw` 讀回空字串，對比測試無從計算）、`apps/web/CLAUDE.md`、`AGENTS.md` 產生檔、`eval/acceptance/matrix.yaml`、探針 `probes/ui_preferences_jsdom_probe.mjs`。gateway、契約、出境路徑零改動；無新依賴。

與 override-three-choices 衝突面：同改 `apps/web/CLAUDE.md` 同一條、`App.css` 標示色、`SettingsPage.tsx`。本卡條文寫成通則、不預列他卡的鍵，override-three-choices 合入時自行登記其鍵；標示色變數名見 design D3。

## 未決

- 真輸入法（注音、倉頡）下 Enter 選字不送出：jsdom 只能模擬事件旗標，我傾向合入前由負責人以 `make dev` 注音實測一次並貼結果；不阻塞提案定稿，阻塞「驗收全綠」報告。
- 跨分頁同步（`storage` 事件）：我傾向本卡不做，另一分頁重新整理即生效；不阻塞。
