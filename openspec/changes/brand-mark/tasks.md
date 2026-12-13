# 任務

## 1. 先寫驗收
- [x] 1.1 `BrandMark.test.tsx`：選單列字標為行內 SVG、無文字 H、`aria-hidden`；`brand-mark.svg` 的路徑與 `BRAND_PATH` 相等；`index.html` 有 SVG 圖示連結且不指向 `public/`（M-213、M-214）

## 2. 實作
- [x] 2.1 `BrandMark.tsx`、`assets/brand-mark.svg`、`App.tsx`、`index.html`、`App.css`（決策 1–4）

## 3. 驗證
- [x] 3.1 變異實錄（v0.2 舊字形時所跑）：SVG 檔路徑改一字（8.5→9）⇒ 1 failed | 1 passed；字標改回文字 H ⇒ 1 failed | 1 passed
- [x] 3.2a `vite build` 後 `dist/index.html` 為 `<link rel="icon" type="image/svg+xml" href="/assets/brand-mark-CIABNW9T.svg" />`
- [ ] 3.2 `make gate-pr` exit 0
- [x] 3.3 實作輪對抗通道評審：CLEARED（0B/0M/0m；次要觀察：`.brand-mark` 舊文字 H 的 font-size／font-weight 已無作用，進 followup）
- [ ] 3.4 真瀏覽器實看（負責人）

## 4. v0.3 改字形（負責人 2026-12-13 選 B）
- [x] 4.1 `BrandMark.test.tsx` 釘住新路徑（改前 1 failed | 2 passed）
- [x] 4.2 `BrandMark.tsx`、`assets/brand-mark.svg` 換路徑；提案決策 1 改稿
- [ ] 4.3 架構（提案）＋對抗（實作）評審：架構 CLEARED 0B/0M/2m（兩條文件漂移已落：元件註解、狀態行與實錄引用）
- [ ] 4.4 `make gate-pr` exit 0
