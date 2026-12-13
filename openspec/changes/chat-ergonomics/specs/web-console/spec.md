## ADDED Requirements

### Requirement: 複製回答與程式碼

回答下方 MUST 提供「複製回答」，每個三反引號程式碼區塊 MUST 各有複製鈕；複製內容 MUST 只含正文或區塊內文字，不含思考、來源、圍欄與語言標籤。剪貼簿不可用時 MUST 顯示失敗提示且不崩潰。

#### Scenario: 複製程式碼區塊
- **WHEN** 使用者按下某程式碼區塊的複製鈕
- **THEN** 剪貼簿 MUST 只收到該區塊內文字

### Requirement: 等待回覆時可續打

等待 gateway 回覆期間輸入框 MUST 可輸入，送出鈕 MUST 停用並以可見文字說明原因；回覆抵達後輸入框 MUST 只在內容仍為剛送出的原文時清空。

#### Scenario: 等待中輸入下一則
- **WHEN** 使用者送出後於回覆前輸入新文字
- **THEN** 回覆抵達後輸入框 MUST 保留新文字

### Requirement: 重試送原文

「以新請求重試」MUST 送出失敗那輪的原文，MUST NOT 以輸入框草稿取代；臨時對話的失敗訊息 MUST 提供重試與放回輸入框。

#### Scenario: 有草稿時重試
- **WHEN** 會話最後一輪失敗且輸入框有新草稿時按下重試
- **THEN** 送出的訊息 MUST 為失敗那輪原文，草稿 MUST 保留

### Requirement: 會話搜尋分組與去向統計

會話欄 MUST 可依標題過濾，並依 `updated_at` 分組為今天、昨天、過去 7 天、過去 30 天、更早；會話標題下 MUST 彙總已完成各輪 gateway 回傳的 `route` 次數。頁面切換後會話選取與草稿 MUST 保留於分頁記憶體，MUST NOT 寫入瀏覽器儲存。

#### Scenario: 搜尋無結果
- **WHEN** 搜尋字串不符任何會話標題
- **THEN** MUST 顯示「沒有符合的會話。」

#### Scenario: 切頁回來
- **WHEN** 使用者在會話頁輸入草稿後切到臨時對話再切回
- **THEN** 草稿 MUST 仍在
