## ADDED Requirements

### Requirement: 工作區側欄

設定頁 MUST 以左側分類欄切換五類設定（風險與出境、模型、雲端、介面、資料），一次只顯示一類，預設第一類；每個既有設定區塊 MUST 恰屬一類；切換分類 MUST NOT 丟棄其他分類中未儲存的輸入。對話頁與會話頁 MUST 各有右側「對話設定」欄，含供應商與模型選擇及四項介面偏好（送出鍵、本地思考預設展開、收到回答自動捲到底、程式碼區塊自動換行）；側欄偏好 MUST 與設定頁讀寫同一個介面偏好鍵，MUST NOT 新增瀏覽器儲存鍵。連結 MUST 使用主題變數配色，深淺兩套對其所在底色對比 MUST ≥4.5:1。寬螢幕下會話列表、對話設定欄與設定分類欄 MUST 隨視窗捲動固定在可視範圍內（sticky），內容超出時各自內部捲動。

主選單 MUST 依序為「會話」「臨時對話」「設定」，進站預設頁 MUST 為「會話」；主選單列 MUST 在任何寬度隨視窗捲動固定於頂端，側欄 MUST 固定於其下方而不被遮住。

#### Scenario: 長對話仍可切頁
- **WHEN** 對話捲到最底
- **THEN** 主選單三個按鈕 MUST 仍在可視範圍可點

#### Scenario: 進站預設頁
- **WHEN** 使用者開啟頁面
- **THEN** 主選單 MUST 依序為會話、臨時對話、設定，且「會話」為目前頁

會話列表與對話設定欄 MUST 各有收合鈕（`aria-expanded`、`aria-controls`），收合後 MUST 保留可視的展開鈕且內容區變寬；初值依介面偏好 `sidebarOpen`／`inspectorOpen`（同一偏好鍵、逐欄白名單、預設 true），點鈕 MUST NOT 寫入偏好。

#### Scenario: 收合右欄
- **WHEN** 使用者在臨時對話頁點「收合對話設定欄」
- **THEN** 對話設定內容 MUST 隱藏、展開鈕 MUST 仍可見且 `aria-expanded="false"`，localStorage MUST 未被寫入

#### Scenario: 長會話捲到底仍可切換會話
- **WHEN** 會話內容捲到最底
- **THEN** 左側會話列表 MUST 仍在可視範圍，可直接切換或編輯會話

#### Scenario: 切換分類保留未儲存輸入
- **WHEN** 使用者在「雲端」分類的金鑰欄輸入文字未送出，切到「介面」再切回「雲端」
- **THEN** 金鑰欄 MUST 仍保有該文字

#### Scenario: 側欄與設定頁同步
- **WHEN** 使用者在對話設定欄把送出鍵改為 Enter
- **THEN** 設定頁「介面」分類 MUST 顯示 Enter 送出，localStorage MUST 只有既有的介面偏好鍵被寫入

#### Scenario: 連結不用瀏覽器預設藍
- **WHEN** 回答附來源連結
- **THEN** 連結 MUST 由 `a`／`a:visited` 規則取主題 `--link`／`--link-visited`，不得落回瀏覽器預設藍

### Requirement: 風險編輯彈窗

凡帶編修參數（對話頁每則結果、會話頁最後一輪已完成者，不論等級）的結果卡片，MUST 只顯示唯讀的標示原文、等級列與「編輯風險」按鈕，標記工具列、依標記重送、三選一與憑證確認片語 MUST 在彈窗內進行。外層彈窗 MUST 為 `role="dialog"`、`aria-modal="true"`；內層確認框 MUST NOT 帶 `aria-modal`。Esc MUST 先關內層，內層未開時才關外層；關外層後焦點 MUST 回到該按鈕，重開時未送出的標記與片語 MUST 保留。彈窗內送出的請求本體 MUST 與改版前相同，送出後彈窗關閉。無編修參數的歷史輪次維持現行呈現。

#### Scenario: 閱讀時不出現編輯控制
- **WHEN** 一則帶編修參數的結果（含被擋與一般回答）未開彈窗
- **THEN** 卡片 MUST NOT 出現三選一按鈕或標記工具列

#### Scenario: Esc 先關內層
- **WHEN** 彈窗內「確認送出」已開，使用者按 Esc
- **THEN** 只關內層，外層 MUST 仍開著且片語保留

#### Scenario: 彈窗內選本機處理
- **WHEN** 使用者開彈窗並選「本機處理」
- **THEN** 送出的請求本體 MUST 與改版前相同，彈窗 MUST 關閉

### Requirement: 表單控制外觀與間距

勾選 MUST 以滑動開關呈現、單選組 MUST 以分段按鈕列呈現，兩者 MUST 仍為原生 `input[type=checkbox]`／`input[type=radio]`，可用鍵盤切換且有可見焦點框；開關開、關兩態與軌道底色對比 MUST ≥3:1（非文字元件）；表單元件之間 MUST 以三階間距變數排版。

#### Scenario: 開關與說明文字對齊
- **WHEN** 任一勾選或單選與其說明文字並列
- **THEN** 兩者 MUST 垂直置中對齊；`App.css` 中 `.switch`、`.segmented` 內的 input MUST 覆寫全域的 `width: 100%` 與上外距

#### Scenario: 開關保留語意
- **WHEN** 讀屏或測試以 `getByRole("checkbox")` 查詢設定頁的「本地思考預設展開」
- **THEN** MUST 取得該 input，切換後偏好隨之改變

### Requirement: 本地回答預設模型跟隨分類模型

本地預設模型 MUST 取 `/v1/settings` 的 `classifier_model`，只套用於對話頁初值、新建會話與任一頁切回 Ollama；已存會話的 target MUST 照伺服器值，MUST NOT 被改寫。兩頁 MUST 共用同一讀取點；設定回應前，本地送出與新增會話 MUST 停用；讀取失敗才回退 `qwen3:4b`。對話頁使用者已手動修改模型 ID 時 MUST NOT 覆蓋。

#### Scenario: make dev 選定小模型
- **WHEN** `/v1/settings` 回 `classifier_model` 為 `qwen3:1.7b`，使用者未改模型 ID 即以本地送出
- **THEN** 請求的 `target.model` MUST 為 `qwen3:1.7b`

#### Scenario: 已存會話不被改寫
- **WHEN** 既有會話存的 target 為 Ollama `qwen3:4b`，`classifier_model` 為 `qwen3:1.7b`
- **THEN** 在該會話送出的 `target.model` MUST 為 `qwen3:4b`

#### Scenario: 設定讀取失敗
- **WHEN** `/v1/settings` 回錯誤
- **THEN** 本地預設模型 MUST 為 `qwen3:4b`，送出不受阻
