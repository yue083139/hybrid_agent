# 工作區側欄：設定分類欄、對話檢視器、面板分組與連結配色 v0.2

檔位：B（使用者可感知的介面行為；純瀏覽器端，不碰出境、憑證、風險口徑，不改 `contracts/`）；主人：@yue083139；狀態：提案 v0.2（提案輪架構 NOT CLEARED 0B/3M/3m，已逐條回稿，見文末「v0.2 返修對照」）。
負責人 2026-12-09 原話：「一些設定移到SIDEBAR 參考RESOLVE的排版(但不要照抄) 適當採用淺色PANEL把它框起來 然後超連結的部分那個藍色太刺眼」；側欄形式選「兩者都要」（設定頁左側分類欄＋對話頁右側設定欄）。追加原話：「設定風險層級可以移到右側或給彈窗之類的 目前有點影響到讀會話」，編輯位置選「彈窗」；同則訊息另提「使用者編輯風險前不需要讓本地先回答」，高危預設處置改 BLOCK 屬 ADR-0002 路由策略，另立 S 卡 `high-risk-default-block`（主人 @yue083139），不在本卡。
1. 選「設定頁改左側分類欄＋右側單一分類內容：風險與出境（風險處置、出境名單）、模型（本機模型、自訂指示）、雲端（雲端供應商、供應商金鑰）、介面（介面、顯示）、資料（資料控制），預設第一類；非目前分類以 `hidden` 保留掛載」／代價是要點一下才看得到其他分類、既有設定頁測試須先切分類／可被「切換分類後先前分類未儲存的輸入消失」或「任一既有區塊不在任何分類」證偽。
2. 選「對話與會話兩頁各加右側『對話設定』欄（底色 `--panel`）：輸入框上方整個模型區移入——供應商、模型 ID／雲端模型、停用與設定不可用提示、模型載入狀態與錯誤、『其他模型（封存）』展開鈕（焦點處理照舊）、重新載入模型、前往設定、會話頁『儲存模型』；移出的輸入元件以 `form` 屬性綁回原表單以保留原生必填與格式檢查；輸入框下方留一行目前目標摘要；另放四項常用介面偏好（送出鍵、本地思考預設展開、收到回答自動捲到底、程式碼區塊自動換行），與設定頁共用 `hybrid-agent.ui-preferences` 同一鍵、不新增儲存鍵」／代價是兩處可改同一偏好／可被「側欄改送出鍵後設定頁仍顯示舊值」或「localStorage 出現新鍵」證偽。
3. 選「本地回答的預設模型改取 `/v1/settings` 的 `classifier_model`（即 `make dev` 選定的分類模型），只在三個時機套用：對話頁初值、新建會話、任一頁切回 Ollama；已存會話的 target 一律照伺服器值不改；兩頁共用新模組 `localModel.ts` 的同一讀取點（整頁只請求一次）；設定回應前本地送出鈕與『新增會話』停用，讀取失敗才回退 `qwen3:4b`；對話頁使用者已手改模型 ID 則不覆蓋」／代價是頁面載入多一次同源請求、回應前短暫停用／可被「`classifier_model` 為 `qwen3:1.7b` 時新建會話或對話頁預設仍送 `qwen3:4b`」或「既有會話存的 `qwen3:4b` 被改送其他模型」證偽。
4. 選「新增 `--group-bg`／`--group-border`（比 `--panel` 淺一階的分組面板）與 `--link`／`--link-visited`（降飽和、對面板對比 ≥4.5:1）兩組變數，深淺兩套各配一份並納入 `themeContrast.test.ts`」／代價是配色變數多四個／可被對比測試任一組合 <4.5 或「`App.css` 的 `a`／`a:visited` 規則未取 `var(--link)`／`var(--link-visited)`」證偽（jsdom 不套用瀏覽器預設樣式，計算色無從判定，改以樣式表解析）。
5. 選「凡帶編修參數（`review`）的結果卡片——對話頁每則結果、會話頁最後一輪已完成者，不論等級——卡片只留唯讀的標示原文、等級列與『編輯風險』按鈕；`ReviewActions`（標記工具列、依標記重送、三選一與憑證確認片語）整組移入外層彈窗 `RiskDialog`（`role="dialog"`、`aria-modal="true"`）。外層關閉以 `hidden` 保留掛載，重開時標記與片語保留；送出後重置並關閉。內層『確認送出』保留 `role="dialog"` 但移除 `aria-modal`（只留一層模態）；Esc 先關內層，內層未開時才關外層，關外層後焦點回按鈕；無 `review` 的歷史輪次照舊」／代價是多點一下、`BlockReview.test.tsx` 須先開彈窗／可被「未開彈窗時卡片出現標記工具列或三選一」或「彈窗內送出的請求本體與改版前不同」或「內層開著按 Esc 連外層一起關」證偽。
6. 選「勾選框改滑動開關、單選改分段按鈕列、滑桿改主題色軌道；一律保留原生 `<input type="checkbox|radio|range">`，只以 `appearance: none` 與相鄰元素重畫外觀；表單元件間距統一以 `--space-1`／`--space-2`／`--space-3`（0.5／0.75／1.25rem）三階；所有勾選與單選標籤一律 `.switch`／`.segmented` 橫列、`align-items: center`，修正現況全域 `input { width: 100%; margin-top: .35rem }`（`App.css`「input, textarea, select { width: 100%;」）使 DataControls、CustomInstructions 的勾選框與文字錯位」（負責人追加原話：「勾選框和左側的敘述文字沒對齊」）（負責人追加原話：「設定的勾選把圓點或方框改掉 去找好看的CHECKBLOCK 每個東西元件之間留一點排版空間」）／代價是自繪外觀要自己處理 focus 與停用狀態／可被「任一勾選或單選改成非 input 元素（失去鍵盤與讀屏語意、既有 `getByRole("checkbox"|"radio")` 測試轉紅）」或「開關開／關兩態與軌道底色對比 <3:1」證偽。
7. 選「主選單列（會話、臨時對話、設定）在所有寬度一律 `position: sticky; top: 0`、底色 `--bg` 並以 `z-index` 壓在內容之上（負責人追加原話：「會話、臨時對話、設定 也要永遠都在視窗內 不能因為對話變長就按不到」）；會話頁左側會話列表、兩頁右側『對話設定』欄、設定頁分類欄一律 `position: sticky; top: calc(var(--nav-height) + var(--space-2))`（`--nav-height` 為選單列高度變數），高度上限 `calc(100vh - var(--nav-height) - 2 × var(--space-2))`、內部各自捲動；sticky 規則只寫在寬螢幕 media query 內（會話列表 `min-width: 701px`、對話設定欄 `min-width: 1001px`、分類欄 `min-width: 761px`），窄螢幕維持現行覆蓋式會話欄、疊放的對話設定欄（不黏）與橫列分類」（負責人追加原話：「會話那邊如果對話滾到底就沒辦法切換\編輯會話 一樣用SIDEBAR隨著視窗滾」；現況 `App.css`「.history-sidebar { align-self: start; max-height: 70vh; overflow-y: auto; }」不黏）／代價是側欄高度受視窗限制／可被「`App.css` 中 `.history-sidebar`、`.inspector`、`.settings-nav` 任一非 sticky 或無 `max-height`」證偽。
8. 選「主選單順序改為『會話、臨時對話、設定』，『對話』更名『臨時對話』，進站預設頁改為第一個『會話』；頁面識別字 `chat` 不改」（負責人追加原話：「對話移到會話後面 然後改成臨時對話」；現況 `App.tsx`「{ id: "chat", label: "對話" }」在首、`useState<Page>("chat")`）／代價是既有以「對話」為名找選單的測試要改名、進站即讀會話列表／可被「主選單順序或名稱不符」或「進站預設頁不是會話」證偽。
9. 選「會話列表（左）與對話設定欄（右）各有收合鈕：收合後縮成約 2.75rem 窄軌、只留展開鈕，內容區隨之變寬；鈕在欄頂、以 ‹／› 箭頭加文字標籤（`aria-label` 收合／展開會話欄、對話設定欄），`aria-expanded`＋`aria-controls`；初始狀態沿用既有『會話欄預設展開』（`sidebarOpen`），右欄在同一偏好鍵新增欄位 `inspectorOpen`（預設 true，設定頁『介面』加『對話設定欄預設展開』）；點鈕只改本分頁狀態不寫偏好（與現行會話欄一致）；窄螢幕左欄維持覆蓋式、右欄收合時只留鈕列」（負責人追加原話：「參考各個HARNESS的側邊欄設計 並給一個展開或收縮的按鈕」）。對標（訓練知識，2026-12-09 未另查）：ChatGPT／Claude.ai 左欄可收合且保留展開鈕；Gemini 展開欄與窄軌切換；VS Code 左右兩欄各自收合；LM Studio 右側設定面板獨立開關；取「收合成窄軌、左右各自獨立」，不取快捷鍵（Ctrl+B 與瀏覽器及輸入框衝突，followup）／代價是偏好多一欄、會話欄現有『會話欄』文字鈕改位置／可被「收合後展開鈕不在可視範圍」「收合時內容區寬度不變」「localStorage 出現新鍵」證偽。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-180～M-188（計畫新增）。

## Why

設定頁現有 9 個頂層區塊直向堆疊（`apps/web/src/SettingsPage.tsx:253`「return <>」起），要找一項設定得一路捲動；對話頁的供應商與模型選擇擠在輸入框上方（`apps/web/src/App.tsx`「<div className="model-controls">」），常調的介面偏好要切到設定頁才能改。連結沒有配色（`App.css` 無 `a` 規則），來源清單的 `<a>`（`apps/web/src/ChatResult.tsx:47`）吃瀏覽器預設純藍，在深色底上刺眼。本地回答預設模型寫死 `qwen3:4b`（`App.tsx:23`、`Conversations.tsx:56`、`:139`），device-fit-classifier 合入後 `make dev` 在負責人筆電選 `qwen3:1.7b`，本地回答會另載 4b，重現卡頓。

## 對標（知識時點：訓練知識，2026-12-09 未另查）

- DaVinci Resolve 偏好設定：左側類別、右側分組框，每組有小標題；Inspector 為右側可收合屬性欄。取「左分類＋右分組框」「右側屬性欄」的結構，不取其深灰配色、分頁籤與字型。
- VS Code 設定：左側目錄樹＋右側內容；ChatGPT／Claude 設定視窗：左側分頁。共通做法是一次只顯示一類。
- 不採「左欄錨點捲動、全部區塊仍直向排列」：仍是長頁面，負責人要的是分欄。

## What Changes

- 新增 `apps/web/src/localModel.ts`：`useClassifierModel()` 回 `{ model, ready }`，模組層快取一次請求。
- `SettingsPage`：外層改兩欄（`nav aria-label="設定分類"`＋內容）；分類按鈕沿用主選單的 `aria-pressed` 模式；每個既有區塊改包在 `.settings-group`（淺色分組面板）內；窄螢幕（≤760px）分類欄改為頂端橫列。
- 新增 `apps/web/src/ConversationInspector.tsx`：`aside aria-label="對話設定"`，內含供應商／模型區（由 `App`、`Conversations` 傳入既有狀態與處理函式，邏輯不動）與四項偏好；窄螢幕（≤1000px）改疊在輸入框上方。
- `App`、`Conversations`：版面改為內容＋右側欄（會話頁為會話列表＋內容＋右側欄）；本地預設模型改讀 `classifier_model`。
- `App.css`：四個新變數、`.settings-layout`、`.settings-group`、`.inspector`、`a`／`a:visited` 規則；`.switch`（勾選框）、`.segmented`（單選組）、`input[type=range]` 外觀與 `--switch-off`／`--switch-on`／`--switch-knob` 三變數；間距三階變數。勾選 4 處（SettingsPage 3、CustomInstructions 1）、單選 2 組（風險處置、匯出模式）、滑桿 2 個（標示濃淡、顯卡預算比例）。
- `ChatResult`：有 `review` 時改顯示原文標示＋「編輯風險」按鈕，`ReviewActions` 包進新元件 `RiskDialog`（`apps/web/src/RiskDialog.tsx`）；`ReviewActions` 本身邏輯與請求不動。
- 規格差異：`web-console` 新增「工作區側欄」「本地回答預設模型跟隨分類模型」「風險編輯彈窗」三條要求。契約差異：無。

## Capabilities

### New Capabilities
無。

### Modified Capabilities
- `web-console`：新增三條要求；既有要求不改。

## Impact

`apps/web/src/{SettingsPage.tsx,App.tsx,Conversations.tsx,ConversationInspector.tsx,ChatResult.tsx,RiskDialog.tsx,BlockReview.tsx,localModel.ts,App.css}`（`BlockReview.tsx` 只改內層確認框的 `aria-modal` 與 Esc 傳遞）、對應測試與 `themeContrast.test.ts`、`eval/acceptance/matrix.yaml`。gateway、契約、出境路徑、風險口徑零改動；不新增 localStorage 鍵（`inspectorOpen` 為既有介面偏好鍵內新欄位，沿用逐欄白名單）；無新依賴。

## 有意不改

- 設定頁各區塊內部邏輯、文案與請求不改，只改外框與位置。
- 不做分類欄搜尋、不記住上次所選分類（重新整理回第一類）。
- 會話頁既有左側會話列表內容與 `sidebarOpen` 偏好語意不改（收合鈕位置與窄軌外觀依決策 9）。
- 已完成歷史輪次的懸停卡片改色（override-three-choices UI4）不移入彈窗：它是單一片段的小卡，不占閱讀版面。
- 高危預設處置（LOCAL→BLOCK）不在本卡，見上。
- 側欄收合快捷鍵不做（followup，主人 @yue083139）；收合狀態不跨重新整理記憶，以「預設展開」偏好決定初值。

## v0.2 返修對照（提案輪架構 0B/3M/3m）

| 發現 | 處置 | 落點 |
|---|---|---|
| M1 本地預設模型的作用範圍與載入中行為未定 | 限三個時機、已存會話不改、共用讀取點、回應前停用 | 決策 3；spec「本地回答預設模型跟隨分類模型」 |
| M2 提案「有 review」與規格「被擋訊息」判據不一 | 統一以「帶 review 的卡片」為準，寫明無 review 時照舊 | 決策 5；spec「風險編輯彈窗」 |
| M3 分組底色上警示文字、次要按鈕、焦點框未納入對比 | 補三組配對；右側欄底色定 `--panel` | 決策 2；tasks 1.4 |
| m4 模型區其餘元件歸屬未定、移出表單失去原生檢查 | 逐項列入右側欄、`form` 屬性綁回 | 決策 2 |
| m5 區塊與勾選數錯 | 9 個區塊、4 處勾選 | Why、What Changes、tasks 1.1 |
| 追加 負責人原話側欄隨視窗捲動 | 決策 7 | spec「工作區側欄」 |
| 追加 負責人原話選單順序與更名 | 決策 8 | spec「工作區側欄」 |
| m6 巢狀彈窗與 Esc、關閉後狀態未定 | 保留掛載、Esc 先關內層、內層去 `aria-modal` | 決策 5；spec |
