# workspace-sidebars 任務 v0.2

## 0 提案

- [ ] 0.1 提案輪架構通道評審（全卡掃）與返修
- [x] 0.2 矩陣 M-180～M-184 登記（計畫新增）

## 1 驗收（先紅）

- [x] 1.1 `SettingsPage.test.tsx`：五類分類按鈕、預設第一類、切換後只顯示該類、既有 9 個頂層區塊各屬一類、切換分類後未儲存輸入保留（M-180）
- [x] 1.2 `ConversationInspector.test.tsx`：對話頁與會話頁皆有 `aside aria-label="對話設定"`，含供應商／模型與四項偏好；側欄改送出鍵後設定頁同步、localStorage 只有既有鍵（M-181）
- [x] 1.3 `LocalModel.test.tsx`（原訂 `App.test.tsx`／`Conversations.test.tsx`；其餘測試以 test-setup 替身固定讀取點，真實讀取須 `vi.unmock` 而它作用於整檔，故獨立成檔，兩頁皆在其中驗）：`classifier_model` 為 `qwen3:1.7b` 時本地預設送 `qwen3:1.7b`；新建會話與切回 Ollama 用它、已存會話照伺服器值、設定回應前本地送出與新增會話停用、讀取失敗回退 `qwen3:4b`、對話頁手改後不被覆蓋、預設模型的讀取整頁只請求一次（「本機處理」既有的另一次 `/v1/settings` 不計入；讀取失敗不自動重試，重新整理才重讀）（M-182）
- [x] 1.4 `themeContrast.test.ts`：`--link`、`--link-visited` 對 `--panel`／`--group-bg`，`--text`、`--muted`、`--alert-fg`、`--secondary-fg`、`--accent` 對 `--group-bg`，深淺兩套皆 ≥4.5；`App.css` 的 `a`／`a:visited` 取 `var(--link)`／`var(--link-visited)`（M-183）
- [x] 1.5 `RiskDialog.test.tsx`＋`BlockReview.test.tsx` 改為先開彈窗：一般回答與被擋皆未開時無標記工具列與三選一；Esc 先關內層再關外層、焦點回按鈕；重開保留標記與片語；彈窗內送出本體不變、送出後關閉（M-184）
- [x] 1.6 `themeContrast.test.ts`：`--switch-on`、`--switch-off` 對 `--group-bg` ≥3:1、`--switch-knob` 對兩態 ≥3:1；`App.css` 解析：`.switch input`、`.segmented input` 皆設 `appearance: none` 且有 `:focus-visible` 規則；`.switch`／`.segmented` 設 `align-items: center` 且其 input 覆寫 `width`、`margin-top`；全 web 原始碼每個勾選與單選的外層標籤皆帶 `.switch` 或位於 `.segmented` 內，且仍為 `<input type="checkbox|radio">`（M-185）
- [x] 1.7 `App.css` 解析：寬螢幕下 `.history-sidebar`、`.inspector`、`.settings-nav` 皆 `position: sticky` 且有 `max-height` 與 `overflow-y: auto`，且 sticky 只出現在寬螢幕 media query 內；`max-width: 700px` 規則中 `.history-sidebar` 仍為 `position: fixed`（M-186）；另驗主選單列（`nav` 外層）不在 media query 內即為 `position: sticky; top: 0` 且有 `z-index`，側欄 `top` 引用 `--nav-height`
- [x] 1.8 `App.test.tsx`：主選單依序會話、臨時對話、設定，進站預設會話；既有測試改以「臨時對話」切頁（M-187）；8 個測試檔原假設進站即對話頁者改用共用輔助 `renderChat()`（render 後點「臨時對話」），假 fetch 依路徑回應，不放寬或刪除既有請求次數、順序與零請求負例，計數必要時只數目標路徑
- [x] 1.9 `ConversationInspector.test.tsx`／`Conversations.test.tsx`／`uiPreferences.test.ts`：左右收合鈕 aria-expanded 切換、收合後展開鈕可見、內容隱藏；`inspectorOpen` 白名單與預設 true、設定頁勾選改初值；點鈕不寫 localStorage（M-188）

## 2 實作

- [x] 2.1 `App.css` 新變數與版面規則
- [x] 2.2 `SettingsPage` 分類欄與分組面板
- [x] 2.3 `ConversationInspector` 與 `App`、`Conversations` 版面
- [x] 2.4 本地預設模型跟隨 `classifier_model`
- [x] 2.5 `RiskDialog` 與 `ChatResult` 卡片精簡
- [x] 2.6 開關、分段按鈕、滑桿外觀與間距三階
- [x] 2.7 三條側欄 sticky
- [x] 2.8 主選單順序、更名與預設頁
- [x] 2.9 左右側欄收合窄軌與 `inspectorOpen` 偏好

## 3 驗證與合入

- [ ] 3.1 `make gate-pr && git commit`（每段）
- [ ] 3.2 實作輪對抗通道評審（只掃 diff）與藥方回驗
- [ ] 3.3 負責人實測（`make dev` 開頁面看版面與連結色）
