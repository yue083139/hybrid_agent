# 版面改由兩側邊界往內排 v0.2

檔位：B（使用者可感知的介面版面；純瀏覽器端樣式，不碰出境、憑證、風險口徑，不改 `contracts/`）；主人：@yue083139；狀態：提案 v0.2（提案輪架構 CLEARED，3 個次要已落稿）。
負責人 2026-12-09 原話：「放到最左側和最右側放MARGIN 現在中間太小了 從兩邊的邊界回來 不要從中間往旁邊的邏輯」。
1. 選「外框 `.app-shell` 拿掉 `max-width: 1080px; margin: 0 auto`，改為撐滿視窗、左右各留 `--shell-gutter`（`clamp(1rem, 1.5vw, 1.5rem)`）邊距；會話列表貼左邊距、對話設定欄貼右邊距，中間對話區取 `minmax(0, 1fr)` 吃下其餘寬度」／代價是超寬螢幕上中間行長變長（followup）／可被「`App.css` 的 `.app-shell` 仍含 `max-width` 或 `margin: 0 auto`」或「1538px 視窗下中間對話區寬度未增加」證偽。
2. 選「設定頁分類欄同樣貼左邊距；右側設定內容區設 `max-width: 60rem` 並靠左（緊接分類欄），避免表單輸入框在寬螢幕被拉成整列」／代價是設定頁右側在寬螢幕留白／可被「設定內容區置中或無上限」證偽。
3. 選「頁首（品牌列、主選單列）一併靠左對齊到同一左邊距；sticky、z-index、窄螢幕覆蓋式會話欄與 1000px 以下疊放規則（workspace-sidebars 決策 7、9）一律不改」／代價是無／可被「`App.css` 中 workspace-sidebars 既有 sticky 或 media query 規則被改動」證偽。
4. 選「中間對話區（兩頁共用的 `.workspace-body` 與 `.workspace > .composer`）設閱讀寬度上限 `max-width: 60rem`，在兩側欄之間以 `justify-self: center` 置中；側欄仍貼兩側邊距」（負責人 2026-12-09 答「上限 60rem 置中（建議）」；真瀏覽器實測負責人視窗 clientWidth 2545px，無上限時中間 1933px、上限後 960px 置中、兩側空白 503／506px、無橫向捲軸）／代價是超寬螢幕中間兩旁留白／可被「`.workspace-body` 或 `.workspace > .composer` 無 `max-width: 60rem` 或未置中」證偽。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-189（計畫新增）。

## Why

`App.css`「.app-shell { max-width: 1080px; margin: 0 auto;」先在視窗中央切出 1080px，再由會話列表（15rem）與對話設定欄（18rem）往內吃，中間只剩約 440px（推算：1080 − 左右內距 80 − 240 − 16 − 288 − 20 ≈ 436）。2026-12-09 真瀏覽器截圖座標框寬 1538px，推算兩側各約 229px 空白（(1538 − 1080) ÷ 2）。

## 對標（知識時點：訓練知識，2026-12-09 未另查）

ChatGPT、Claude.ai、VS Code、LM Studio 的側欄皆貼視窗邊緣、主內容區吃下中間剩餘寬度；ChatGPT、Claude.ai 另對訊息文字設閱讀行長上限並在主內容區內置中。本卡兩者皆取（決策 4 經負責人選定）。

## What Changes

- `apps/web/src/App.css`：`.app-shell` 改全寬與邊距變數；`.settings-content` 加 `max-width: 60rem`（不改 `.settings-layout` 欄定義）；`.workspace-body`、`.workspace > .composer` 加 `max-width: 60rem`＋置中。
- 不改任何元件結構、偏好、請求。

## 有意不改

- workspace-sidebars 的 sticky、z-index、收合窄軌、窄螢幕規則。
- 標示字詞浮動卡 `.hl-card` 自左緣往右展開、無翻轉；寬螢幕兩側空白消失後，收合對話設定欄時行尾字詞的卡片可能超出右緣（舊病：視窗 <1080px 時已存在）。本卡只在 3.3 量測，修正列 followup（主人 @yue083139）。
