## ADDED Requirements

### Requirement: 整體上下文判定不因 JSON 框架誤中而鎖死

會話整體上下文判定的命中 MUST 只作用於各輪內容：落在 JSON 框架的命中 MUST 忽略，部分落在跳脫序列或跨輪的命中 MUST 擴到所在輪內容的碼位邊界後遮罩；遮罩與不出境名單及標記字面值 MUST 只在逐輪判定比對。逐輪遮罩投影不對齊 MUST 仍判高危。

#### Scenario: 換行後的 email
- **WHEN** 會話中送出「請寄信」換行接 email
- **THEN** 該則 MUST 判 SENSITIVE 並遮罩 email 後出境，MUST NOT 判 CLASSIFIER_UNAVAILABLE

#### Scenario: 名單詞等於框架字
- **WHEN** 不出境名單含 `role` 而訊息內容不含該詞
- **THEN** 該則 MUST NOT 因名單判 HIGH_RISK

#### Scenario: 會話中的憑證覆寫
- **WHEN** 會話訊息含憑證、使用者以正確確認詞覆寫
- **THEN** 覆寫 MUST 生效，憑證 MUST 以占位符出境
