# 任務

## 0. 前置
- [x] 0.1 真瀏覽器量測現況（1538px 視窗、中間約 440px）

## 1. 先寫驗收
- [ ] 1.1 `themeContrast.test.ts`（樣式表解析）：`.app-shell` 無 `max-width`、無 `margin: 0 auto`，含 `--shell-gutter` 邊距；`.settings-layout` 內容欄有 `max-width`；workspace-sidebars 的 sticky 規則仍在（M-189）

## 2. 實作
- [ ] 2.1 `App.css` 依決策 1～3 修改

## 3. 驗證
- [ ] 3.1 `make gate-pr`
- [ ] 3.2 實作輪對抗通道評審
- [ ] 3.3 真瀏覽器量測：1538px 視窗下會話頁與臨時對話頁中間對話區寬度、側欄貼邊
