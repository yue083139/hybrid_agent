# 任務

## 0. 前置
- [x] 0.1 真瀏覽器量測現況（1538px 視窗、中間約 440px）

## 1. 先寫驗收
- [x] 1.2 `themeContrast.test.ts`：按鈕內距、行高、七處按鈕列 `gap: var(--button-gap)`、`.history-item` 間距（M-190）
- [x] 1.3 `HighlightCard.test.tsx`：按住左鍵經過不開、計時中按下取消且收起未固定卡片、選出文字後放開不固定；懸停開卡後卡內按鈕仍生效、放開未送達後懸停仍開卡（實作輪評審 B1、m2）；標題無引號；`themeContrast.test.ts` 標題大字粗體（M-191）
- [x] 1.1 `themeContrast.test.ts`（樣式表解析）：`.app-shell` 無 `max-width`、無 `margin: 0 auto`，含 `--shell-gutter` 邊距；`.settings-layout` 內容欄有 `max-width`；中間對話區與輸入框 60rem 上限並置中；workspace-sidebars 的 sticky 規則仍在（既有 M-186 測試）（M-189）

## 2. 實作
- [x] 2.1 `App.css` 依決策 1～4 修改
- [x] 2.3 決策 6 `HighlightCard.tsx`、`.hl-card-word`
- [x] 2.2 決策 5 按鈕內距與 `--button-gap`；補實作輪評審 m1（`width: 100%`、外框任何 margin auto 與固定 width、後加覆寫）

## 3. 驗證
- [x] 3.1 `make gate-pr`
- [ ] 3.2 實作輪對抗通道評審
- [ ] 3.3 真瀏覽器量測：1538px 視窗下會話頁與臨時對話頁中間對話區寬度、側欄貼邊（右緣以 clientWidth 為準）；另記收合對話設定欄時行尾標示字詞浮動卡是否超出右緣
