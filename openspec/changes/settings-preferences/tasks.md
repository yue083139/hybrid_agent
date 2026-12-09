# 設定頁「介面」偏好 v1.0

## 1 提案與驗收
- [x] 1.1 精簡四件套、探針 `probes/ui_preferences_jsdom_probe.mjs`、矩陣 M-120～M-123，`make gate-docs` 綠後提交。
- [x] 1.2 提案輪架構通道評審（協調者派）並收斂。
  - 程序偏離：實作提交 fc987cc 早於提案輪評審，未照 B 檔順序。提案輪架構 NOT CLEARED（0B/1M/1m），藥方 M1、m1 已回改提案與實作；實作輪對抗 CLEARED（附 m2，已回改）
- [x] 1.3 先寫驗收：`uiPreferences.test.ts`（D1）、`themeContrast.test.ts`（D3、D4）、`Preferences.test.tsx`（D2、D4、D5、D7）、`SendKey.test.tsx`（D6），對原碼跑出紅燈並留輸出。
  - 原碼：`Test Files 4 failed (4)`、`Tests 5 failed | 1 passed (6)`（三檔因 `./uiPreferences` 不存在整檔紅；`themeContrast` 5 紅）；變異：拿掉組字判斷 ⇒ `SendKey` 5 紅，淺色 `--muted` 改 `#8a96a3` ⇒ `--muted 對 --bg: 2.80` 紅

## 2 實作
- [x] 2.1 `uiPreferences.ts` 讀寫與訂閱（D1、D2）。
- [x] 2.2 `App.css` 改變數、淺色一套、字級與程式碼換行規則（D3、D4）。
- [x] 2.3 `App` 寫 `<html>` 屬性、跟隨系統監聽、單則對話送出鍵與自動捲動（D3、D6、D7）。
- [x] 2.4 `ChatResult` 思考初始展開與程式碼區段（D5、D7）。
- [x] 2.5 `Conversations` 會話欄初始值、送出鍵、自動捲動（D6、D7）。
- [x] 2.6 `SettingsPage`「介面」區塊與還原預設。
- [x] 2.7 `apps/web/CLAUDE.md` 通則條文（D9）、`make sync-agents`；矩陣 M-120～M-122 改 covered，M-123 待負責人實測為 partial。

## 3 驗證與交付
- [x] 3.1 `make gate-pr` 綠後提交，貼末行。
- [ ] 3.2 負責人以 `make dev` 實測：注音輸入選字按 Enter 不送出（兩種模式）、淺色主題目視可讀。
- [x] 3.3 實作輪對抗通道評審（只掃 diff）並收斂。
  - 對抗 CLEARED；次要 m2（預設 Ctrl＋Enter 送出、圍欄語言標籤被丟）已補 D2 註記並改為顯示標籤
