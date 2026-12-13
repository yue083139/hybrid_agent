## ADDED Requirements

### Requirement: 偏好回答語言設定

設定頁 MUST 提供「偏好回答語言」單選（不指定／繁體中文／簡體中文／英文），只送出列舉值；寫入失敗 MUST 保留原選擇並顯示錯誤；介面 MUST NOT 顯示或送出固定句原文。

#### Scenario: 改為英文
- **WHEN** 使用者選「英文」
- **THEN** 介面 MUST 以 `PUT /v1/answer-language` 送出 `{"language":"EN"}`，成功後顯示為已選
