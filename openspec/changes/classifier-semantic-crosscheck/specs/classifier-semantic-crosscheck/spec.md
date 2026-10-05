# 單向語意交叉驗證規格（v0.3）

負責人2026-10-05最新裁定：「16門檻記為follow-up，優先接線前端，API契約審批通過，雲端先實作OPENAI」。本卡完整180筆門檻與規則誤擋改為#16 follow-up，主人@yue083139；保留FAIL實錄與原門檻值，接線可先推進，故障高危／零出境不變。

## ADDED Requirements

### Requirement: 本地語意訊號只升高危

系統 MUST 在遮罩副本檢查固定的合約條件、未公開公司資料與殘留個資訊號；命中或檢查故障一律高危，未命中仍執行原模型完整分類鏈，不可直接SAFE。

#### Scenario: 未遮罩客戶帳號與已遮罩信箱混合

- **WHEN** 固定規則在信箱已遮罩的文字中辨識到客戶帳號數字
- **THEN** HIGH_RISK、category含PII，雲端呼叫零次

#### Scenario: 只有已遮罩的欄位

- **WHEN** 規則未命中，且原始完整模型鏈判沒有剩餘敏感內容
- **THEN** 沿用既有SENSITIVE／CLOUD_MASKED，不因規則未命中直接放行

#### Scenario: 規則例外

- **WHEN** 本地語意規則檢查失敗
- **THEN** HIGH_RISK CLASSIFIER_UNAVAILABLE，雲端零呼叫

### Requirement: 規則來源使用獨立原因碼

契約經負責人批准後系統 SHALL 使用SEMANTIC_RULE表示本地語意訊號判高危；保持原category與route語意，前端支援新碼並用繁中說明。

#### Scenario: 規則命中而沒有模型呼叫

- **WHEN** 固定語意規則命中高危資料
- **THEN** 回SEMANTIC_RULE，不假稱MODEL_FLAGGED，保持設定的BLOCK或LOCAL

### Requirement: 正式驗收保持真實狀態並遵循負責人裁定

系統 MUST 保持英文保留集、標註與全部安全及延遲門檻；完整180筆FAIL不得報PASS。負責人已將未達門檻裁為#16 follow-up，先完成前端接線，runtime故障高危與零出境MUST保持。

#### Scenario: 純規則開發樣本通過但完整驗收失敗

- **WHEN** 原型測試通過而正式門禁任一項不達標
- **THEN** 依負責人最新裁定列#16 follow-up，不減少樣本、不降低門檻、不以英文保留集調參
