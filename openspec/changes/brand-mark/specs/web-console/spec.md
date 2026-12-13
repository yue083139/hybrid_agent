## ADDED Requirements

### Requirement: 品牌圖示

選單列字標 MUST 以 H、A 結合的品牌字形呈現並跟隨深淺主題；頁面 MUST 提供同一字形的 SVG 分頁圖示，且圖示檔 MUST 由前端打包供應，不放 `public/` 根目錄。

#### Scenario: 選單列字標
- **WHEN** 使用者開啟任一頁
- **THEN** 選單列字標 MUST 為品牌字形的圖示而非文字

#### Scenario: 分頁圖示
- **WHEN** 瀏覽器載入首頁
- **THEN** 文件 MUST 宣告 SVG 分頁圖示，且其網址 MUST 位於打包產物 `/assets/` 或為內嵌資料
