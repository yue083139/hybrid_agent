# 整體介面統一為黑白簡約玻璃風 v0.1

檔位：B（使用者可感知的介面外觀與預設主題；純瀏覽器端樣式，不碰出境、憑證、風險口徑，不改 `contracts/`）；主人：@yue083139；狀態：提案 v0.1。
負責人 2026-12-11 原話：「統一一下整體軟體前端介面，可以參考soft_fin的設計，不要太擁擠、走簡約風」「我希望整體是黑白色調 風格可類似」；預設主題問答選「預設改淺色＋深色同構」。
1. 選「兩套主題的非風險色一律改中性灰階（R、G、B 三通道差 ≤ 8）：淺色白底黑字、主色＝近黑 `#18181b`；深色近黑底白字、主色＝近白 `#f4f4f5`；風險語意色（徽章、紅黃綠標示、警示、危險鈕）保留彩色」／代價是推翻 settings-preferences D3「深色數值照現況不變」的鎖（負責人「整體是黑白色調」）、主按鈕失去青綠辨識色／可被「中性變數清單任一值三通道差 > 8」或「風險變數被改成灰階」證偽。
2. 選「預設主題由深色改淺色；`main.tsx` 首次渲染前同步把解析後主題寫上 `<html data-theme>`，免深色閃一下」／代價是未存偏好的既有使用者進站即換淺色／可被「未存偏好時 `data-theme` 為 dark」或「首次渲染前 `data-theme` 未設」證偽。
3. 選「仿 software_fin 液態玻璃材質，改為黑白：卡片（`.panel`）半透明白／半透明深灰面＋毛玻璃＋髮絲框＋柔和陰影、圓角 20px；控制項圓角 10px；背景兩團靜止的中性灰柔光（不做漂移動畫，簡約）」；材質值以非 hex 變數（`--surface`、`--glass-bg`、`--hairline`、`--shadow-card`…）兩主題各定一份／代價是半透明面的實際底色在 `--bg` 與 `--panel` 之間，對比由兩端下界保證（真瀏覽器 3.3 目視）／可被「任一材質變數只在一個主題定義」或「`.panel` 未取 `var(--surface)`、圓角非 `var(--radius-card)`」證偽。
4. 選「頂部合併為一條 sticky 玻璃列：品牌（字標＋『本機優先』膠囊）移入 `.main-nav` 左側，主選單按鈕改膠囊分頁（未選透明、選中淡灰底）；拿掉頁首標語『每則訊息的風險與去向，都看得見。』與頁首底線」／代價是標語不再顯示／可被「頁面仍有獨立 `<header>` 列」或「`.main-nav` 無 `backdrop-filter`」證偽。
5. 選「留白與字體：字體堆疊改 `-apple-system, "Segoe UI", "PingFang TC", "Noto Sans TC", "Microsoft JhengHei"`；`h1` 1.5rem／600；卡片內距 1.5rem、卡片間距 1.25rem」／代價是同一畫面可見內容略少／可被「`.panel` 內距 < 1.5rem」證偽。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-192、M-193、M-194。

## Why

目前介面是 settings-preferences 時期的藍灰深色配色加硬邊框卡片，頁首品牌列、標語、主選單、頁標題四層疊在上方，負責人要求「不要太擁擠、走簡約風」並與 software_fin 視覺一致、但改黑白色調。

## 對標（知識時點：2026-12-11 讀 `C:\workspace\software_fin\software_fin-openspec\web\src\styles.css`、`theme.ts`）

software_fin：`#eef2f4` 底＋四團模糊光暈、玻璃頂欄 `blur(28px) saturate(180%)`、內容卡半透明白 `rgba(255,255,255,.82)`、卡圓角 22px、控制圓角 10px、髮絲線 `rgba(60,60,67,.12)`、雙層柔陰影。本卡取其材質、圓角、留白，色彩換中性灰階；光暈改兩團靜止灰。黑白 UI 另參 Vercel Geist、shadcn/ui zinc 色階（訓練知識）。

## What Changes

- `apps/web/src/App.css`：兩主題色值（決策 1）、材質變數與規則（決策 3）、頂列（決策 4）、留白與字體（決策 5）。
- `App.tsx`：頂列結構、背景光暈元素；`main.tsx`＋`uiPreferences.ts`：預設淺色、首繪前套主題（決策 2）。
- 測試：`themeContrast.test.ts` 改深色鎖定值、M-186 選單底色斷言改玻璃；`Preferences.test.tsx`、`uiPreferences.test.ts` 預設值。

## 有意不改

- 版面寬度、側欄 sticky／收合、按鈕內距與 `--button-gap`（edge-anchored-layout、workspace-sidebars）。
- 風險標示色 `--hl-block`／`--hl-mask`／`--hl-allow` 與濃淡偏好（override-three-choices）。
- `matchMedia` 不存在時「跟隨系統」解析為深色（settings-preferences D3）。
