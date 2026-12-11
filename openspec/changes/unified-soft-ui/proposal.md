# 整體介面統一為黑白簡約玻璃風 v0.2

檔位：B（使用者可感知的介面外觀與預設主題；純瀏覽器端樣式，不碰出境、憑證、風險口徑，不改 `contracts/`）；主人：@yue083139；狀態：提案 v0.2（提案輪架構 NOT CLEARED 1B/2M/1m，已全數落稿；B 檔提案輪上限 1 輪，餘由實作輪核）。
負責人 2026-12-11 原話：「統一一下整體軟體前端介面，可以參考soft_fin的設計，不要太擁擠、走簡約風」「我希望整體是黑白色調 風格可類似」；預設主題問答選「預設改淺色＋深色同構」。
1. 選「兩套主題的**中性變數**一律灰階（R、G、B 三通道差 ≤ 8）：`--bg --text --panel --border --rule --muted --secondary-fg --input-bg --input-border --button-bg --button-fg --button-border --accent --pill-border --nav-on-bg --thinking-fg --group-bg --group-border --link --link-visited --switch-off --switch-on --switch-knob`；淺色白底黑字、主色＝近黑 `#18181b`，深色近黑底白字、主色＝近白 `#f4f4f5`；**風險變數**保留彩色：`--badge-*`、`--alert-fg`、`--hl-*`（含 `--hl-allow-line`）、`--danger-*`」／代價是推翻 settings-preferences D3「深色數值照現況不變」的鎖（負責人「整體是黑白色調」）、主按鈕失去青綠辨識色、連結只靠底線辨識／可被「中性清單任一值三通道差 > 8」或「風險清單任一值三通道差 ≤ 8」證偽。
2. 選「預設主題由深色改淺色，**樣式表預設倒過來**：`:root` 定淺色、`:root[data-theme="dark"]` 覆寫深色；無 `data-theme` 屬性時（JS 執行前的首格畫面）本來就是淺色，不另在 `main.tsx` 寫一份主題解析」（架構評審發現 2：模組腳本延後執行，同步寫屬性擋不住首格深色）／代價是推翻 settings-preferences D2「預設值＝現況」的主題一項；存過任何偏好者已存 `theme:"dark"`，升版後仍是深色，只有從未存過的使用者換淺色；「還原預設」變淺色／可被「`:root` 不是淺色值」或「未存偏好時 `data-theme` 為 dark」證偽。
3. 選「仿 software_fin 材質改黑白：卡片（`.panel`）`--surface` 半透明面＋髮絲框＋柔和陰影、圓角 20px，**不加** `backdrop-filter`；毛玻璃只給 `.main-nav`（列內無 fixed 子元素）；控制項圓角 10px；背景兩團靜止柔光，顏色取 `--panel`」（架構評審發現 1：`backdrop-filter` 使元素成為 fixed 子元素的定位基準，卡內風險彈窗與標示抽屜會只蓋住卡片）。材質底色一律寫成 `--panel` 的 RGB 加不透明度、不透明度 ≥ .9，使合成底色落在 `--bg`↔`--panel` 與「捲過選單列的最深／最淺內容」之間有下界（架構評審發現 3）／代價是卡片無毛玻璃、光暈極淡／可被「`backdrop-filter`、`filter`、`transform` 出現在 `.main-nav` 以外的規則」或「材質不透明度 < .9」或「選單列文字對『玻璃疊最壞內容』合成底色對比 < 4.5」證偽。
4. 選「頂部合併為一條 sticky 玻璃列：品牌（字標＋『本機優先』膠囊）移入 `.main-nav` 左側，主選單按鈕改膠囊分頁（未選透明、選中淡灰底）；拿掉頁首標語『每則訊息的風險與去向，都看得見。』與頁首底線（未決呈裁：我傾向拿掉，不阻塞）」／代價是標語不再顯示／可被「頁面仍有獨立 `<header>` 列」或「`.main-nav` 無 `backdrop-filter`」證偽。
5. 選「留白與字體：字體堆疊改 `-apple-system, "Segoe UI", "PingFang TC", "Noto Sans TC", "Microsoft JhengHei"`；`h1` 1.5rem／600；卡片內距 1.5rem、卡片間距 1.25rem；設定分類欄按鈕去框同主選單；風險彈窗四顆處置鈕擠不下就換行、字不折行（3.3 截圖見「本機處\n理」被擠成兩行）；頁標題與頁說明（會話、臨時對話）一組放左上角；會話頁標題靠左、改名／刪除成組靠右；輸入框下方兩顆送出鈕成組靠右；錯誤訊息與重試鈕留間距；會話欄加『會話列表』標題；會話標題列（標題、改名、刪除）以實色懸浮於選單列下方、疊層低於選單列與彈窗；兩頁輸入框預設一行、依內容長高最多五行（`field-sizing: content`）（負責人：「下拉之後也要看的到、按的到」「打字框預設就一行字的高度 如果超過一行再根據行數增加 最多5行高」）（負責人 2026-12-11 實看後原話：「會話那頁很怪 然後黑色按鈕還是跟文字擠在一起 臨時對話、對話只留在這個分頁，重新整理即清空 應該一起放在左上角」）」／代價是同一畫面可見內容略少／可被「`.panel` 內距 < 1.5rem」證偽。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-192、M-193、M-194。

## Why

目前介面是 settings-preferences 時期的藍灰深色配色加硬邊框卡片，頁首品牌列、標語、主選單、頁標題四層疊在上方，負責人要求「不要太擁擠、走簡約風」並與 software_fin 視覺一致、但改黑白色調。

## 對標（知識時點：2026-12-11 讀 `C:\workspace\software_fin\software_fin-openspec\web\src\styles.css`、`theme.ts`）

software_fin：`#eef2f4` 底＋四團模糊光暈、玻璃頂欄 `blur(28px) saturate(180%)`、內容卡半透明白 `rgba(255,255,255,.82)`、卡圓角 22px、控制圓角 10px、髮絲線 `rgba(60,60,67,.12)`、雙層柔陰影。本卡取其材質、圓角、留白，色彩換中性灰階；光暈改兩團靜止灰。黑白 UI 另參 Vercel Geist、shadcn/ui zinc 色階（訓練知識）。

## What Changes

- `apps/web/src/App.css`：兩主題色值（決策 1）、材質變數與規則（決策 3）、頂列（決策 4）、留白與字體（決策 5）。
- `App.tsx`：頂列結構、背景光暈元素；`uiPreferences.ts`：預設淺色（決策 2），`main.tsx` 不改。
- 測試：`themeContrast.test.ts` 主題區塊對調、深色鎖定值改新值、M-186 選單底色斷言改玻璃、材質合成對比與 `backdrop-filter` 白名單；`Preferences.test.tsx`、`uiPreferences.test.ts` 預設值。

## 有意不改

- 版面寬度、側欄 sticky／收合、按鈕內距與 `--button-gap`（edge-anchored-layout、workspace-sidebars）。
- 風險標示色 `--hl-block`／`--hl-mask`／`--hl-allow` 與濃淡偏好（override-three-choices）。
- `matchMedia` 不存在時「跟隨系統」解析為深色（settings-preferences D3）。
