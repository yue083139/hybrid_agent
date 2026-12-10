# 任務

## 1. 先寫驗收
- [ ] 1.1 `themeContrast.test.ts`：中性清單三通道差 ≤ 8、風險清單三通道差 > 8（附負例）；`dark()`／`light()` 改取 `:root[data-theme="dark"]`／`:root`；深色鎖定值改新值；兩主題對比沿用既有 PAIRS（M-192）
- [ ] 1.2 `uiPreferences.test.ts`、`Preferences.test.tsx`：預設淺色；`themeContrast.test.ts`：`:root` 為淺色值（M-193）
- [ ] 1.3 `themeContrast.test.ts`：材質變數兩主題皆定義、RGB＝`--panel`、不透明度 ≥ .9；選單列 `--text`／`--muted` 對「玻璃疊 `--button-bg`、`--danger-bg`、`--hl-block-bg`、`--text`」合成底色對比 ≥ 4.5；`backdrop-filter`／`filter`／`transform` 只准出現在 `.main-nav`；`.panel` 取 `--surface`／`--radius-card`、內距 ≥ 1.5rem；品牌在選單列內、無獨立 header（M-194，各附負例）

## 2. 實作
- [ ] 2.1 `App.css` 決策 1、2、3、5
- [ ] 2.2 `App.tsx` 頂列與光暈（決策 3、4）
- [ ] 2.3 `uiPreferences.ts` 決策 2

## 3. 驗證
- [ ] 3.1 `make gate-pr`
- [ ] 3.2 實作輪對抗通道評審
- [ ] 3.3 真瀏覽器截圖：淺色、深色各三頁；風險編輯彈窗蓋滿視窗且壓在選單列上；正式建置首格無深色閃爍
