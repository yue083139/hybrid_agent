## ADDED Requirements

### Requirement: 黑白簡約介面

介面非風險用色 MUST 為中性灰階：淺色主題白底黑字、深色主題近黑底白字，主色取前景色；風險語意色（風險徽章、紅黃綠標示、警示文字、危險按鈕）MUST 保留彩色。內容卡 MUST 為半透明面＋毛玻璃＋髮絲框、圓角 20px；頂部 MUST 為單一 sticky 玻璃列，含品牌與主選單。

#### Scenario: 預設主題為淺色
- **WHEN** 使用者未保存任何介面偏好時進站
- **THEN** 樣式表無 `data-theme` 屬性時的預設 MUST 為淺色，App 寫入的 `data-theme` MUST 為 `light`

#### Scenario: 彈窗不被卡片困住
- **WHEN** 使用者在訊息卡內開啟風險編輯彈窗
- **THEN** 遮罩 MUST 蓋滿整個視窗並壓在頂部選單列之上

#### Scenario: 黑白主題仍可讀
- **WHEN** 使用者選淺色或深色主題
- **THEN** 所有文字、按鈕、風險徽章與紅黃標示與其底色的對比 MUST ≥ 4.5:1，非風險色 MUST 為灰階

## MODIFIED Requirements

### Requirement: 介面偏好
設定頁 SHALL 提供「介面」區塊，可設定：本地思考預設展開或收合、主題（跟隨系統／淺色／深色）、訊息字級（小／中／大）、送出鍵（Enter 或 Ctrl＋Enter）、收到回答自動捲到底、程式碼區塊自動換行、會話欄與對話設定欄預設展開或收合，變更 MUST 即時生效。未保存偏好時 MUST 為：思考收合、淺色、中字級、Ctrl＋Enter 送出、不自動捲動、程式碼換行、會話欄與對話設定欄展開。輸入法組字中按 Enter MUST NOT 送出。淺色與深色主題下文字與其底色對比 MUST ≥ 4.5:1，含紅黃標示。

#### Scenario: 組字中按 Enter
- **WHEN** 送出鍵為 Enter 且輸入法正在組字時按下 Enter
- **THEN** 訊息 MUST NOT 送出

#### Scenario: 淺色主題可讀
- **WHEN** 使用者選淺色主題
- **THEN** 所有文字、按鈕、風險徽章與紅黃標示與其底色的對比 MUST ≥ 4.5:1
