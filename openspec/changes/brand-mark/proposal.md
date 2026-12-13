# 品牌圖示：H、A 結合字形，並作為分頁圖示 v0.3

檔位：B（使用者可感知的介面外觀；純瀏覽器端，不碰出境、憑證、風險口徑，不改 `contracts/`，不新增請求或儲存鍵）；主人：@yue083139；狀態：v0.3 改字形（v0.2 兩輪評審 CLEARED 並已合入 #65；v0.3 只改決策 1 的字形，另走一輪架構＋對抗評審）。
負責人 2026-12-13 原話：「可以設計一個icon換掉目前的黑底H字樣，我偏好H、A的結合，然後順便讓網頁的灰地球改成這個icon」。
v0.2 已隨 #65 合入 dev；v0.3 從 dev 另開 `feat/brand-mark-ligature`。

1. 選「字形＝HA 連字：H 的左直筆＋A 的兩斜筆（A 取代 H 的右直筆），橫槓一筆貫穿兩個字母；單一 SVG 路徑 `M6 7V25M13 25L19.5 7L26 25M6 17H23.1`（viewBox 32×32、筆寬 2.8、圓端圓角）」——v0.3 改稿：負責人 2026-12-13 看過第二輪六個候選（A 原版內嵌尖頂、B 連字、C 梯形、D H 中站 A、E 小寫 ha、F A 穿橫槓；各含深淺底 96px、32px、16px 與分頁示意）後原話「b」選定 B，取代 v0.2 的內嵌尖頂字形（舊路徑 `M9 7V25M23 7V25M9 18H23M9 18L16 8.5L23 18`，第一輪草稿實錄 `probes/results/2026-12-13-brand-mark-preview.png` 保留作歷史，有意不改）；新字形實錄 `probes/results/2026-12-13-brand-mark-ligature.png`（深底 256／64／32／16px）；第二輪六候選預覽只發在對話中的預覽頁，未入庫／代價是 16px 下 A 的兩斜筆與橫槓交會處較密／可被「`BRAND_PATH` 不等於上述路徑」或「16px 下辨認不出左直筆與 A 的尖頂」證偽。
2. 選「選單列字標改為 `BrandMark` 元件輸出的行內 SVG，筆畫 `currentColor`，方塊沿用 `.brand-mark` 的 `--button-bg`／`--button-fg`，深淺主題自動跟隨；`aria-hidden`，可及名稱仍由旁邊的『hybrid_agent』文字提供」；字形與方塊底即原文字 H 所用的同一對顏色，WCAG 對比淺色 17.72（#ffffff／#18181b）、深色 16.12（#18181b／#f4f4f5）／代價：無／可被「`.brand-mark` 內仍是文字 H」或「深色主題字形與方塊底對比 < 3」證偽。
3. 選「分頁圖示＝`apps/web/src/assets/brand-mark.svg`（固定近黑 `#18181b` 圓角方塊＋近白 `#fafafa` 字形，因分頁列底色不可知、SVG 圖示讀不到頁面 CSS 變數），`index.html` 以 `<link rel="icon" type="image/svg+xml" href="/src/assets/brand-mark.svg">` 引用，由 Vite 打包進 `dist/assets/` 或內嵌為 data URI」——web 規範禁放 `public/` 根目錄檔；探針：gateway `StaticFiles` 在本機 Windows 對 `.svg` 回 `image/svg+xml`（Windows 上 `mimetypes` 受登錄檔影響，此結果只證明本機；建置產物另由 tasks 3.2 核）；分頁圖示對比 16.97（#fafafa／#18181b），gateway 未設 CSP，兩種產物皆可載入／代價是舊瀏覽器（不支援 SVG 分頁圖示者）仍顯示預設圖示／可被「`dist/index.html` 的 icon 指向 `/src/` 或 `public/` 路徑」證偽。
4. 介面字標與分頁圖示共用同一路徑常數 `BRAND_PATH`，`brand-mark.svg` 的路徑由測試比對相等，免得兩處漂移／可被「改了常數而 SVG 檔沒跟著改時測試仍綠」證偽。

矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-213、M-214。

## Why
目前字標是黑底白字「H」，沒有分頁圖示，瀏覽器分頁顯示預設灰色地球，多分頁時找不到本產品。

## 產品現在要不要（merge 第三問）
負責人原話提出（證實需求）。成本：一個 SVG 檔、一個元件，無新依賴、無新請求、無新儲存鍵。

## 有意不改（followup，主人 @yue083139）
- PNG／ICO 多尺寸與 Apple touch icon：目前只在本機桌面瀏覽器使用，另卡。

## What Changes
- 新增 `apps/web/src/BrandMark.tsx`、`apps/web/src/assets/brand-mark.svg`；改 `App.tsx` 字標、`index.html` 圖示連結、`App.css` 字標樣式。

## Impact
- web-console 規格新增「品牌圖示」需求。
