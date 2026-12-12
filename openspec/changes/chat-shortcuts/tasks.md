# 任務

## 1. 先寫驗收
- [x] 1.1 `Shortcuts.test.tsx`：說明面板開關與 Esc、`/` 聚焦且輸入框內照常輸入、組字中不觸發、Ctrl＋K 聚焦搜尋、Ctrl＋Shift＋O 新增會話、改名 Esc 取消不送出、窄螢幕選完收欄（M-203、M-204）

## 2. 實作
- [x] 2.1 `shortcuts.ts`、`ShortcutHelp.tsx`、`App.tsx`、`ConversationInspector.tsx`（決策 1、2）
- [x] 2.2 `Elapsed.tsx`（決策 3）；`Conversations.tsx`（決策 1、3、4）；`App.css` 樣式

## 3. 驗證
- [x] 3.1 變異實錄：拿掉組字守門 ⇒ 組字測試紅；拿掉「輸入元件內不攔 `/`」⇒ 聚焦測試紅；拿掉窄螢幕收欄 ⇒ 收欄測試紅。原組字測試連按兩次互相抵銷而假綠，已改逐一斷言
- [x] 3.2 `make gate-pr` exit 0（web 279、openspec 34）；`tsc -b`＋`vite build` 通過
- [x] 3.3 實作輪對抗通道評審：CLEARED 0B/1M/2m。M-1（刪除確認開著時新增會話，確認框轉指新會話）藥方＝create() 關閉改名與刪除確認＋模態框開著時只放行說明面板鍵；m-1（模態框背後搶焦點）同上，並排除 hidden 祖先內常駐的 RiskDialog；m-2 補寬螢幕斷言。變異：拿掉 create 重設 ⇒ 1 紅、拿掉模態守門 ⇒ 2 紅、不排除 hidden ⇒ 1 紅；輪次已用完
- [ ] 3.4 真瀏覽器實看（負責人）
