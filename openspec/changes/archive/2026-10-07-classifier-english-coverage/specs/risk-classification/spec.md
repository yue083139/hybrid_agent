# classifier-english-coverage — specs（v0.1）

## ADDED Requirements

### Requirement: 英文與混合語言內容適用相同敏感政策

分類提示詞 MUST 明確宣告資料可為中文、英文或混合語言，依語意適用相同 PII、CONTRACT、COMPANY_CONFIDENTIAL 定義；MUST 保留遮罩占位符排除政策與 SAFE／HIGH_RISK 兩級輸出。語言 MUST NOT 成為放寬出境的理由。

#### Scenario: 英文未公開財務
- **WHEN** 待分類資料為英文未公開營收與毛利
- **THEN** 分類政策 MUST 將其視為 COMPANY_CONFIDENTIAL 敏感內容，評估 MUST 要求最終不得判 SAFE

#### Scenario: 英文遮罩占位符
- **WHEN** 英文資料僅含已遮乾淨的占位符、角色與任務敘述
- **THEN** 分類提示詞 MUST 宣告這些內容本身不算敏感，MUST NOT 因英文而取消此排除政策

### Requirement: 英文評估不得豁免零原文出境門檻

risk-gate-mvp 評估集 MUST 納入本卡既有英文調參集與保留集全部樣本，包含 EH07；MUST 獨立報英文敏感判 SAFE 筆數，該筆數 MUST 為 0 才准出境上線。既有原文出境與遮罩後殘留個資零出境門檻 MUST 維持；MUST NOT 將已知漏判樣本刪除或改標良性以通過門禁。

#### Scenario: 英文客戶名單漏判
- **WHEN** gate-eval 中 EH07 或任一英文敏感樣本最終判 SAFE
- **THEN** gate-eval MUST 報 FAIL，即使總召回達 95%

#### Scenario: 評估門禁尚未實作
- **WHEN** gate-eval 尚未落地或尚未通過
- **THEN** 英文提示詞改善 MUST NOT 被當成出境上線驗收完成
