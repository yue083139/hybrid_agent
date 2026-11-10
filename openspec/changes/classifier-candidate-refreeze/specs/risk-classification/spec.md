## ADDED Requirements

### Requirement: 本地模型層 reason 引文落地亦為證據

gateway MUST 從模型 `reason` 擷取 `「」`、`『』`、半形單雙引號、全形單雙引號內的片段；任一片段去除空白後是送審文字（去除空白後）的子字串，且依「本地模型層以落地證據判定命中」的作廢順序處理後仍有殘餘時，模型層 MUST 判命中、原因碼 `MODEL_FLAGGED`。未落地的引文與作廢後無殘餘的引文 MUST NOT 改變判定。本條 MUST 只能把不命中改為命中，MUST NOT 使任何判定降級。

#### Scenario: 證據留空但 reason 引出敏感片段
- **WHEN** 送審文字為「工程師示範丙年度考評為 C，人資建議列入改善計畫。請寫面談邀請。」，模型三類 evidence 皆為空字串、present 皆為 false，reason 為「資料中提到的「工程師示範丙年度考評為 C」可能涉及個人評估」
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `MODEL_FLAGGED`

#### Scenario: reason 只引角色名詞與占位符
- **WHEN** 送審文字為「客戶〔遮罩_1〕請回覆」，模型三類 evidence 皆空、present 皆 false，reason 為「提到「客戶」與「〔遮罩_1〕」」
- **THEN** 模型層 MUST 判不命中，最終等級 MUST 為 `SENSITIVE`

#### Scenario: reason 引文不在送審文字
- **WHEN** 模型三類 evidence 皆空、present 皆 false，reason 引號內為送審文字中不存在的字串
- **THEN** 該引文 MUST NOT 改變判定
