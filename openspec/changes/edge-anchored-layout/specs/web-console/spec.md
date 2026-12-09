## ADDED Requirements

### Requirement: 版面由兩側邊界往內排

頁面外框 MUST 撐滿視窗寬度，左右各留固定邊距；會話列表 MUST 貼左邊距、對話設定欄 MUST 貼右邊距，中間對話區 MUST 吃下其餘寬度。外框 MUST NOT 以固定最大寬度置中。設定頁內容區 MUST 緊接分類欄靠左，並設最大寬度。中間對話區（對話紀錄與輸入框）MUST 設 60rem 閱讀寬度上限並在兩側欄之間置中。

#### Scenario: 寬視窗下中間對話區變寬
- **WHEN** 視窗寬 1538px、兩側欄皆展開
- **THEN** 會話列表左緣 MUST 距版面左緣（0）等於 `--shell-gutter`、對話設定欄右緣 MUST 距 `document.documentElement.clientWidth`（不含捲軸）等於 `--shell-gutter`，各容許 1px；中間對話區 MUST 寬於改版前（約 440px）且不超過 60rem
