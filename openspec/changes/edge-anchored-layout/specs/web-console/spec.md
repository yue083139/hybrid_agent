## ADDED Requirements

### Requirement: 版面由兩側邊界往內排

頁面外框 MUST 撐滿視窗寬度，左右各留固定邊距；會話列表 MUST 貼左邊距、對話設定欄 MUST 貼右邊距，中間對話區 MUST 吃下其餘寬度。外框 MUST NOT 以固定最大寬度置中。設定頁內容區 MUST 緊接分類欄靠左，並設最大寬度。中間對話區（對話紀錄與輸入框）MUST 設 60rem 閱讀寬度上限並在兩側欄之間置中。

#### Scenario: 寬視窗下中間對話區變寬
- **WHEN** 視窗寬 1538px、兩側欄皆展開
- **THEN** 會話列表左緣 MUST 距版面左緣（0）等於 `--shell-gutter`、對話設定欄右緣 MUST 距 `document.documentElement.clientWidth`（不含捲軸）等於 `--shell-gutter`，各容許 1px；中間對話區 MUST 寬於改版前（約 440px）且不超過 60rem

### Requirement: 按鈕間距

按鈕 MUST 有加大的內距（`.7rem 1.25rem`），所有按鈕列之間 MUST 取同一間距變數 `--button-gap`（≥ .75rem），MUST NOT 寫死各自的像素值。

#### Scenario: 主選單按鈕加大後仍在選單列內
- **WHEN** 任一頁面載入
- **THEN** 主選單按鈕高度 MUST 不超過 `--nav-height`，收合鈕 MUST 維持自身尺寸不受全域內距影響

### Requirement: 拖曳選取時不顯示標示卡片

滑鼠左鍵按住期間，標示字詞浮動卡 MUST NOT 因懸停而出現；按下左鍵 MUST 取消待開卡片並收起未固定的卡片；在字詞上選出文字後放開 MUST NOT 固定卡片。卡片標題 MUST 不加引號、以大字粗體呈現。

#### Scenario: 拖曳選取經過標示字詞
- **WHEN** 使用者按住左鍵拖曳選取範圍並經過標示字詞超過 300ms
- **THEN** 卡片 MUST NOT 出現，標記工具列 MUST 不被遮擋
