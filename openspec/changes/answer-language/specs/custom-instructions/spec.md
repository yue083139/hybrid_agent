## MODIFIED Requirements

### Requirement: 指示的附帶 MUST 依指示等級決定，判定失敗時不得出境

雲端與本機回答 MUST 同一口徑：指示當則等級 `SAFE` MUST 原文附帶；`SENSITIVE` MUST 只以遮罩後文字附帶，占位符 MUST 與訊息雙向避開（訊息遮罩避開指示原文中的占位符字樣，指示遮罩避開訊息原文、遮罩後文字與還原表鍵）；`HIGH_RISK`（含判定器例外、逾時、輸出無法解析、名單不可用、金鑰庫讀取失敗、遮罩重算失敗、命中不出境標記）MUST NOT 附帶，訊息仍依自身判定路由。人工覆寫 MUST 只作用於訊息，MUST NOT 使 `HIGH_RISK` 指示附帶。`instructions_status` MUST 由出境咽喉在最終路由定下後算出；最終路由為 `BLOCK`（含本地不可用）時 MUST 為 `NONE`。

#### Scenario: 判定器故障時指示零出境
- **WHEN** 指示的判定器拋例外，訊息本身判 `SAFE`，使用者選定雲端供應商
- **THEN** 雲端轉接器 MUST 被呼叫 1 次，其系統欄位 MUST 為空或只含回答語言固定句（answer-language），全部呼叫參數序列化後 MUST NOT 含指示文字，回應 `instructions_status` MUST 為 `WITHHELD`

#### Scenario: 會話路徑判定器故障
- **WHEN** 同上情境經 `/v1/conversations/{conversation_id}/chat`
- **THEN** 同上斷言成立，會話輪次結果的 `instructions_status` MUST 為 `WITHHELD`

#### Scenario: 敏感指示遮罩後附帶
- **WHEN** 指示含一個合成 email（`SENSITIVE`），訊息也含另一個合成 email
- **THEN** 雲端收到的系統欄位與訊息 MUST NOT 含任一 email，兩者占位符集合 MUST 不相交，回答中的兩個占位符 MUST 各自還原為對應原文，`instructions_status` MUST 為 `APPLIED_MASKED`

#### Scenario: 本機回答不附帶高危指示
- **WHEN** 指示判 `HIGH_RISK`，訊息路由為 `LOCAL`
- **THEN** 本地模型收到的 messages MUST NOT 含指示文字；若含 system 角色，其內容 MUST 只為回答語言固定句（answer-language），雲端轉接器呼叫次數 MUST 為 0，`instructions_status` MUST 為 `WITHHELD`

#### Scenario: 本機回答後切回雲端
- **WHEN** 指示含合成機密詞（`HIGH_RISK`），會話第一輪 `target=ollama` 本機回答，之後會話目標改為雲端並送出 `SAFE` 訊息
- **THEN** 第二輪雲端呼叫的系統欄位 MUST 為空或只含回答語言固定句（answer-language），全部呼叫參數 MUST NOT 含該機密詞

#### Scenario: 指示原文含占位符字樣
- **WHEN** 指示原文含字樣 `〔遮罩_1〕`（`SAFE`），訊息含一個合成 email
- **THEN** 訊息使用的占位符 MUST NOT 為 `〔遮罩_1〕`，雲端回答原樣含 `〔遮罩_1〕` 時還原後 MUST 仍為 `〔遮罩_1〕`

#### Scenario: 本地不可用
- **WHEN** 指示 `SAFE`，訊息 `HIGH_RISK`，本地模型回答失敗
- **THEN** 回應 `route` MUST 為 `BLOCK`，`instructions_status` MUST 為 `NONE`
