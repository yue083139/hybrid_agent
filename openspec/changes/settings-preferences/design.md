# 設定頁「介面」偏好 v1.0 — 設計

## Context

基線 `origin/dev` 2b80504。瀏覽器儲存現況只有模型 ID 偏好（`apps/web/src/modelPreferences.ts:3`「const key = (provider: CloudProvider) => `hybrid-agent.model.${provider}`;」），元件規範只放行這一項（`apps/web/CLAUDE.md:7`「模型 ID 偏好依 `cloud-model-tiers` 保留。」）。回答以純文字 `white-space: pre-wrap` 呈現（`apps/web/src/App.css:24`「.message, .answer { white-space: pre-wrap; overflow-wrap: anywhere; }」），目前沒有程式碼區塊的呈現。

對標（知識時點 2026-12-09，來源見 `docs/reviews/settings-page-benchmark.md` 1.1、1.2 節）：主題三選一七家明載；字級 OW／LC／LH／CB；送出鍵 OW `ctrlEnterToSend`、LC「Press Enter to send」；思考預設展開 LC「Open Thinking Dropdowns by Default」；自動捲動 OW／LC／LH；程式碼換行 CB；OW 的預設介面設定「只套用未自訂者」，與本卡「預設＝現況、存了才覆寫」同構。

## Goals / Non-Goals

**Goals:** 七項偏好可在設定頁調整、即時生效、重新整理後保留；壞資料不崩潰。
**Non-Goals:** 跨分頁即時同步；後端保存或跨裝置同步；Markdown 渲染（只切出三反引號區段）；強調色與自訂字型（研究判不適用）；標示濃淡（override-three-choices 的範圍）。

## Decisions

### D1 單一鍵、逐欄白名單
鍵 `hybrid-agent.ui-preferences`，值為 JSON 物件，七欄：`thinkingOpen: boolean`、`theme: "system"|"light"|"dark"`、`fontSize: "small"|"medium"|"large"`、`sendKey: "enter"|"ctrl-enter"`、`autoScroll: boolean`、`codeWrap: boolean`、`sidebarOpen: boolean`。讀取：原字串超過 1024 字元、`JSON.parse` 失敗、或結果不是一般物件 ⇒ 全部預設；物件內單欄型別或值不在白名單 ⇒ 該欄預設，其餘保留；未知欄位忽略，下次寫入時捨棄。寫入只序列化白名單七欄。`localStorage` 讀寫拋例外 ⇒ 只在本分頁記憶體生效（比照 `modelPreferences.ts`）。值域全為列舉與布林，結構上不可能存入對話內容或金鑰。
證偽欄：可證偽；`uiPreferences.test.ts` 寫入 `{"theme":"neon","fontSize":"large"}` 讀回 `theme=dark`（預設）、`fontSize=large`；寫入 `{壞`、`[]`、`null`、1025 字元字串皆讀回全預設；`localStorage.setItem` 拋例外時 `save` 不拋、`load` 仍回記憶體值；寫入後鍵值的欄位集合恰為七欄。jsdom 行為見 D8 探針。

### D2 預設值＝現況
`thinkingOpen=false`、`theme=dark`、`fontSize=medium`、`sendKey=ctrl-enter`、`autoScroll=false`、`codeWrap=true`、`sidebarOpen=true`。理由：既有使用者升版後畫面與操作不變；Enter 目前在輸入框是換行，`ctrl-enter` 保住此習慣。「跟隨系統」不設為預設，避免淺色系統的使用者升版後突然換色。
證偽欄：可證偽；既有 vitest（`Thinking.test.tsx` 斷言預設收合、`Conversations.test.tsx`）一行不改仍綠；`Preferences.test.tsx` 斷言無鍵時 `<html>` 屬性為 `dark`／`medium`／`true`、輸入框按 Enter 不送出。
有意變更（評審 m2 補註）：預設 `ctrl-enter` 下按 Ctrl／⌘＋Enter 會送出，現況此組合無作用；回答中三反引號圍欄改以 `pre` 呈現（D5），現況整段為純文字。兩者都不影響未使用該按鍵或無圍欄的回答。

### D3 主題以 CSS 變數＋`data-theme`
`App.css` 所有顏色改 `var(--…)`；`:root` 定深色（數值照現況不變），`:root[data-theme="light"]` 覆寫淺色。標示相關變數名固定為 `--hl-block-bg/--hl-block-fg/--hl-mask-bg/--hl-mask-fg/--hl-allow-line`，override-three-choices 改淡色疊色時沿用這組名字並以各主題的 `--bg`／`--panel` 重算對比。`theme=system` 時 `App` 以 `matchMedia('(prefers-color-scheme: light)')` 解析為 `light`／`dark` 並監聽 `change`；`matchMedia` 不存在時解析為 `dark`。`<html>` 上只寫解析後的值。
證偽欄：可證偽；`themeContrast.test.ts` 以 Vite `?raw` 匯入讀 `App.css`（`vite.config.ts` 對 `App.css` 開 `test.css.include`，否則讀回空字串），解析兩個區塊的變數，逐對計算 WCAG 2.x 對比（文字／底：text-bg、text-panel、muted-bg、muted-panel、secondary-panel、text-input、button-fg/bg、nav 選取、思考、三種 badge、alert、hl-block、hl-mask、danger），全部 ≥ 4.5；負例：同一函式算 `#777777` 對 `#ffffff` 必須 < 4.5（4.478）。提案期以同公式預算的淺色組合最低 5.99（accent 對 bg）、深色最低 6.18（hl-mask）。

### D4 字級與程式碼換行以 `<html>` 屬性驅動 CSS
`data-font-size` 控 `--message-font-size`（small .9rem／medium 1rem／large 1.15rem），只作用在 `.message`、`.answer`、`.code-block`（對標 CB「只作用於訊息」）；`.thinking-body` 取其 0.85 倍，保住現況思考字級（原繼承 `.thinking` 的 .85rem）。`data-code-wrap="false"` 時 `.code-block` 為 `white-space: pre; overflow-x: auto`，預設 `pre-wrap`。
證偽欄：可證偽；`Preferences.test.tsx` 改偏好後斷言 `<html>` 屬性值；CSS 落點由 `themeContrast.test.ts` 同檔解析斷言 `[data-code-wrap="false"] .code-block` 規則含 `white-space: pre`。

### D5 回答中的三反引號區段改以 `<pre class="code-block">` 呈現
`ChatResult` 以 ```` /```([^\n]*)\n([\s\S]*?)```/g ```` 切出區段，區段外仍是原純文字節點；圍欄行的語言標籤（如 `python`）以小字純文字顯示在 `pre` 上方，只有三個反引號記號本身與收尾圍欄前的換行不顯示；未閉合的圍欄視為一般文字。全程文字節點，不用 `dangerouslySetInnerHTML`。思考區不切（維持純文字）。
證偽欄：可證偽；`Preferences.test.tsx` 斷言含圍欄的回答產生一個 `pre.code-block`、其文字等於圍欄內容、`<img onerror>` 字樣以文字呈現不產生元素；未閉合圍欄不產生 `pre`。取捨：不做語法高亮與語言標籤，需求未證實。

### D6 送出鍵
兩個輸入框（單則、會話）共用 `submitOnKey(event, sendKey)`：`event.nativeEvent.isComposing` 為真或 `keyCode===229` ⇒ 直接返回；`enter` 模式下無修飾 Enter 送出、Shift+Enter 換行；`ctrl-enter` 模式下 Ctrl 或 ⌘＋Enter 送出、純 Enter 換行。送出時 `preventDefault` 並在表單送出鈕未停用時呼叫 `form.requestSubmit()`，與點按鈕走同一條驗證與 `busy` 防重送。
證偽欄：可證偽（jsdom 部分）；`SendKey.test.tsx` 兩模式各斷言送出／不送出，`isComposing:true` 與 `keyCode:229` 皆斷言 `fetch` 零次；送出鈕停用時按鍵零送出。真輸入法屬倉外行為且無法自動化（見 proposal 未決），由負責人以注音實測。

### D7 自動捲動、思考展開、會話欄
自動捲動：`autoScroll=true` 時，單則對話某則 `result`／`error` 落地、或會話頁 `current.turns` 長度或最後一輪狀態改變後，對最後一則 `article` 呼叫 `scrollIntoView({block:"end"})`（不存在時略過）。思考：`<details open={thinkingOpen}>`，使用者手動切換後同一則不被重設。會話欄：`useState(sidebarOpen)` 只作為初始值，頁內切換照舊。
證偽欄：可證偽；`Preferences.test.tsx` 以替身 `scrollIntoView` 斷言開時被呼叫、關時零次；`thinkingOpen=true` 時 `details.open===true`；`sidebarOpen=false` 時 `#history-sidebar` 為 hidden。

### D8 jsdom 探針
`probes/ui_preferences_jsdom_probe.mjs` → `probes/results/ui-preferences-jsdom.txt`：
~~~text
jsdom 30.1.1
requestSubmit 型別 function
requestSubmit 後 submit 事件次數 1
KeyboardEvent isComposing 初始化 true
KeyboardEvent keyCode 229 初始化 229
matchMedia 型別 undefined
scrollIntoView 型別 undefined
localStorage 型別 object
壞 JSON 解析拋出 SyntaxError
~~~
結論：`requestSubmit` 與組字旗標可在 jsdom 直接測；`matchMedia`、`scrollIntoView` 不存在，程式須先判存在（D3、D7 的退路即由此來），測試以替身注入。
證偽欄：可證偽；重跑探針指令即可。

### D9 規範條文寫成「介面偏好鍵」通則
`apps/web/CLAUDE.md` 該條改為：localStorage 只可寫已批准卡登記的 `hybrid-agent.` 前綴介面偏好鍵，不得含對話內容或金鑰，儲存不可用不崩潰；值格式與驗證依各登記卡（模型 ID 依 `cloud-model-tiers` 的 cloud-model-selection 規格存原字串；`hybrid-agent.ui-preferences` 依本卡 D1）。不預列其他卡的鍵，override-three-choices 合入時自行登記其鍵。
證偽欄：屬取捨，理由：兩卡並行改同一條，通則讓後合者只需加一個鍵名、不必改語意；不把本卡 JSON 規則套到模型 ID 鍵（評審 M1）。`ModelSelection.test.tsx` 不改仍綠證模型 ID 鍵行為未變；`make gate-agents` 證 `AGENTS.md` 已同步。

## Risks / Trade-offs

- [`App.css` 全檔換變數，與 override-three-choices 改標示色衝突] → 後合者解；變數名在 D3 寫死。
- [Ctrl+Enter 不是多數人習慣] → 預設維持現況，使用者可切 Enter。
- [三反引號切段改變回答呈現] → 只在有圍欄時生效；無圍欄回答 DOM 與現況相同（`.answer` 純文字）。
- 回滾：退版即回現況；殘留的 `hybrid-agent.ui-preferences` 鍵無人讀取，無害。
