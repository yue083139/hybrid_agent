# 任務

## 1. 先寫驗收
- [x] 1.1 `Notify.test.tsx`：背景完成發固定字樣通知且不含問題或回答、標題加註並於回到分頁還原、失敗字樣不同、預設關閉不提示、前景不提示、拒絕權限時退回標題並說明、勾選才要權限（M-205、M-206）
- [x] 1.2 `uiPreferences.test.ts`：`notifyDone` 白名單與預設 false；`Preferences.test.tsx` 欄位集合更新（M-205）

## 2. 實作
- [x] 2.1 `notify.ts`、`uiPreferences.ts`（決策 1、2）
- [x] 2.2 `SettingsPage.tsx`（決策 3）；`App.tsx`、`Conversations.tsx` 觸發點（決策 4）

## 3. 驗證
- [x] 3.1 變異實錄：拿掉 `document.hidden` 判斷 ⇒ 前景測試紅；通知內文加上頁面文字 ⇒ 不含原文斷言紅
- [x] 3.2 `make gate-pr` exit 0（web 292、openspec 35）；`tsc -b` 通過
- [ ] 3.3 實作輪對抗通道評審
- [ ] 3.4 真瀏覽器實看（負責人）
