# 任務

## 1. 先寫驗收
- [x] 1.1 `CopyButton.test.tsx`：複製回答只含正文、程式碼區塊逐一複製不含圍欄與標籤、剪貼簿拒絕不崩潰、提示數秒消失、拒絕路由無複製鈕（M-195）
- [x] 1.2 `ConversationErgonomics.test.tsx`：搜尋與日期分組、重試送失敗原文且草稿保留、等待中可續打且只清已送原文、碼位計數、去向統計、停用原因（M-196～M-198）
- [x] 1.3 `TempChatErgonomics.test.tsx`：等待中可續打與停用原因、失敗重試與放回、碼位與不帶前文說明、切頁回來草稿仍在（M-196、M-197、M-199）

## 2. 實作
- [x] 2.1 `copy.ts`、`ChatResult.tsx`（決策 1）
- [x] 2.2 `Conversations.tsx`、`conversationGroups.ts`、`conversationMemory.ts`（決策 2～7）
- [x] 2.3 `App.tsx`（決策 2、3、5、8）；`App.css` 樣式

## 3. 驗證
- [x] 3.1 變異實錄：新驗收對原元件全紅；只回退重試一行即紅（Expected「失敗的問題」／Received「下一題草稿」）
- [x] 3.2 `make gate-pr` exit 0（web 273、openspec 33）；`tsc -b` 通過（b68de0e 修正 B-1 負例夾具型別）
- [x] 3.3 實作輪對抗通道評審：NOT CLEARED 1B（重試帶草稿標記→錯位放行個資）；藥方＝重試一律帶失敗輪自己的標記＋負例（回退即送出 ALLOW 0–11）；輪次已用完
- [ ] 3.4 真瀏覽器實看（負責人）
