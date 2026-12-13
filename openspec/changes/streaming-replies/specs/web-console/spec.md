# 網頁規格 delta v0.2（streaming-replies）

## ADDED Requirements

### Requirement: 回答逐段顯示並可停止

對話頁與會話頁 SHALL 經 streaming-replies 的串流端點送出，逐段以純文字顯示草稿；收到 `done` MUST 以其結果取代草稿，收到 `error` MUST 丟棄草稿並顯示錯誤（`LOCAL_UNAVAILABLE` 顯示「本機模型中途沒有回應」）。生成中送出鈕 MUST 換成「停止」，按下即中斷連線；會話頁停止後 MUST 以 gateway 保存的輪次為準重新載入。`stopped=true` 的回答 MUST 標示已停止。串流解析遇未知事件、非 JSON 資料、終止事件後仍有事件或缺終止事件 MUST 視為錯誤。前端 MUST NOT 把草稿寫入瀏覽器持久儲存。

#### Scenario: 停止生成
- **WHEN** 使用者在會話頁收到部分回答後按「停止」
- **THEN** 請求 MUST 被中斷，重新載入後最後一輪顯示 gateway 保存的部分回答與「已停止生成」標示

#### Scenario: 結尾驗證失敗
- **WHEN** 已顯示部分草稿後收到 `error` `PROVIDER_ERROR`
- **THEN** 草稿 MUST 被移除，畫面顯示錯誤文案
