## ADDED Requirements

### Requirement: 工作區側欄

設定頁 MUST 以左側分類欄切換五類設定（風險與出境、模型、雲端、介面、資料），一次只顯示一類，預設第一類；每個既有設定區塊 MUST 恰屬一類；切換分類 MUST NOT 丟棄其他分類中未儲存的輸入。對話頁與會話頁 MUST 各有右側「對話設定」欄，含供應商與模型選擇及四項介面偏好（送出鍵、本地思考預設展開、收到回答自動捲到底、程式碼區塊自動換行）；側欄偏好 MUST 與設定頁讀寫同一個介面偏好鍵，MUST NOT 新增瀏覽器儲存鍵。連結 MUST 使用主題變數配色，深淺兩套對其所在底色對比 MUST ≥4.5:1。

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

被擋訊息（含高危降級本地回答）的風險編輯 MUST 在彈窗內進行：會話卡片只顯示帶標示的原文、等級與「編輯風險」按鈕；彈窗 MUST 為 `role="dialog"`、`aria-modal="true"`，Esc 或取消 MUST 關閉並把焦點還給該按鈕；彈窗內依標記重送與三選一送出的請求本體 MUST 與改版前相同，送出後彈窗關閉。

#### Scenario: 閱讀時不出現編輯控制
- **WHEN** 一則訊息被擋且未開彈窗
- **THEN** 卡片 MUST NOT 出現三選一按鈕或標記工具列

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

對話頁與會話頁選 Ollama（本地）時，預設模型 MUST 取 `/v1/settings` 的 `classifier_model`；讀取失敗才回退 `qwen3:4b`；使用者已手動修改模型 ID 時 MUST NOT 覆蓋。

#### Scenario: make dev 選定小模型
- **WHEN** `/v1/settings` 回 `classifier_model` 為 `qwen3:1.7b`，使用者未改模型 ID 即以本地送出
- **THEN** 請求的 `target.model` MUST 為 `qwen3:1.7b`

#### Scenario: 設定讀取失敗
- **WHEN** `/v1/settings` 回錯誤
- **THEN** 本地預設模型 MUST 為 `qwen3:4b`，送出不受阻
