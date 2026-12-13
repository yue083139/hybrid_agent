## ADDED Requirements

### Requirement: 背景分頁回覆完成提示

介面偏好 MUST 提供 `notifyDone`（同一偏好鍵、逐欄白名單、預設 false）。開啟且分頁不可見時，回覆成功或失敗 MUST 在分頁標題加註並於回到分頁時還原；已獲通知權限時 MAY 發系統通知，其內容 MUST 只含固定字樣，MUST NOT 含使用者問題、回答、模型或風險等級。通知權限 MUST 只在使用者於設定頁開啟此偏好時請求。

#### Scenario: 背景完成
- **WHEN** 偏好開啟、分頁在背景，且一則回覆完成
- **THEN** 系統通知內容 MUST 為「回覆已完成」，且 MUST NOT 含問題或回答文字

#### Scenario: 預設不打擾
- **WHEN** 使用者未開啟偏好
- **THEN** 介面 MUST NOT 請求通知權限、發通知或改分頁標題
