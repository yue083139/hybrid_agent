# 任務

## 1. 先寫驗收
- [ ] 1.1 `themeContrast.test.ts`：中性變數三通道差 ≤ 8、風險變數仍彩色（附負例）；深色鎖定值改新值；兩主題對比沿用既有 PAIRS（M-192）
- [ ] 1.2 `uiPreferences.test.ts`、`Preferences.test.tsx`：預設淺色；`applyInitialTheme()` 首繪前寫 `data-theme`（M-193）
- [ ] 1.3 `themeContrast.test.ts`：材質變數兩主題皆定義；`.panel` 取 `--surface`／`--radius-card`、內距 ≥ 1.5rem；`.main-nav` 玻璃底＋`backdrop-filter`、品牌在列內、無獨立 header（M-194）

## 2. 實作
- [ ] 2.1 `App.css` 決策 1、3、5
- [ ] 2.2 `App.tsx` 頂列與光暈（決策 3、4）
- [ ] 2.3 `uiPreferences.ts`、`main.tsx` 決策 2

## 3. 驗證
- [ ] 3.1 `make gate-pr`
- [ ] 3.2 實作輪對抗通道評審
- [ ] 3.3 真瀏覽器截圖：淺色、深色各三頁，目視玻璃面上文字可讀、無深色閃爍
