# 任務

## 1. 先寫驗收
- [x] 1.1 `EditQuestion.test.tsx`：臨時對話編輯問題放回並聚焦；有草稿時改標取代；放回輸入框不帶舊草稿標記（送出無 marks）；會話頁已完成輪次可編輯（M-207、M-208）

## 2. 實作
- [x] 2.1 `ChatResult.tsx` 新增 `edit` 參數（決策 1、2）
- [x] 2.2 `App.tsx` `putBack()`、`Conversations.tsx` `putBack()`（決策 1、3）

## 3. 驗證
- [x] 3.1 變異實錄：`putBack()` 拿掉清除標記 ⇒ 「放回輸入框不得帶走草稿標記」紅
- [x] 3.2 `make gate-pr` exit 0（web 297、openspec 36）；`tsc -b` 通過
- [x] 3.3 實作輪對抗通道評審：NOT CLEARED 0B/1M/0m；M-1（覆寫失敗後一般送出沿用 RAW 覆寫）藥方＝重試快取不沿用帶覆寫的請求（決策 4）＋負例，修正前紅、修正後綠；開方評審回驗：藥方落點成立（拿掉 `!old.override` 即紅）；另補無覆寫一般送出的冪等重試測試（停用沿用即紅），並移除誤提交的 node_modules 符號連結。輪次已用完
- [ ] 3.4 真瀏覽器實看（負責人）
