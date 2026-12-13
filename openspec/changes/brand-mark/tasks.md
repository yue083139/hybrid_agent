# 任務

## 1. 先寫驗收
- [ ] 1.1 `BrandMark.test.tsx`：選單列字標為行內 SVG、無文字 H、`aria-hidden`；`brand-mark.svg` 的路徑與 `BRAND_PATH` 相等；`index.html` 有 SVG 圖示連結且不指向 `public/`（M-213、M-214）

## 2. 實作
- [ ] 2.1 `BrandMark.tsx`、`assets/brand-mark.svg`、`App.tsx`、`index.html`、`App.css`（決策 1–4）

## 3. 驗證
- [ ] 3.1 變異實錄：SVG 檔路徑改一字 ⇒ 1.1 紅；字標改回文字 H ⇒ 1.1 紅
- [ ] 3.2 `vite build` 後 `dist/index.html` 的 icon 指向 `/assets/` 或 data URI；`make gate-pr` exit 0
- [ ] 3.3 實作輪對抗通道評審
- [ ] 3.4 真瀏覽器實看（負責人）
