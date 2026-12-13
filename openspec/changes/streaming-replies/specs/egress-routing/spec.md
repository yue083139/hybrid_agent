# 出境路由規格 delta v0.2（streaming-replies）

## MODIFIED Requirements

### Requirement: 遮罩後文字不得含原片段，回應必須在本機還原

送往雲端的 `SENSITIVE` 請求 MUST NOT 含任何規則層片段原文；遮罩對照表 MUST 只存在該次請求的記憶體中，MUST NOT 寫入日誌或持久化；雲端回應中的占位符 MUST 在回傳使用者前還原；串流端點 MUST 逐段還原，且 MUST 扣住未閉合的占位符開頭直到可判定，使對照表內的占位符不被切在兩個 `delta` 之間，逐段還原的串接等於對全文一次還原的結果；`/v1/chat` 回應 MUST 含片段位置。

#### Scenario: 遮罩與還原
- **WHEN** `SENSITIVE` 請求含身分證 `A123456789`，雲端回應引用了其占位符
- **THEN** 送出的文字 MUST NOT 含 `A123456789`，回傳使用者的回答 MUST 含 `A123456789`

#### Scenario: 串流逐段還原
- **WHEN** 同上請求經串流端點，占位符被切在兩段之間送達
- **THEN** `delta` 串接 MUST 含 `A123456789`，MUST NOT 含該占位符 `〔遮罩_1〕`，且 MUST 等於非串流端點對同一回應還原的回答
