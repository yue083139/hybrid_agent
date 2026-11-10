## MODIFIED Requirements

### Requirement: 本地模型層必須判定規則層遮罩後的文字

規則層命中的片段 MUST 先換成不帶類別名的占位符，再把遮罩後文字交本地模型層判定；本地模型層判定為命中（見「本地模型層以落地證據判定命中」）時，最終等級 MUST 為 `HIGH_RISK`；只有遮罩後模型層判不命中、注入偵測器明確回 false，且規則層片段數不為 0 時，最終等級才可為 `SENSITIVE`。

#### Scenario: 規則層只遮到部分個資
- **WHEN** 請求含一個 email 與規則層抓不到的帳號、地址、姓名，遮罩後模型層對 `PII` 引出含姓名的落地證據
- **THEN** 最終等級 MUST 為 `HIGH_RISK`

#### Scenario: 規則層遮乾淨且模型層判安全
- **WHEN** 請求含身分證與手機，遮罩後模型層三類證據皆為空且 present 皆為 false，注入偵測器回 `injection` 為 false
- **THEN** 最終等級 MUST 為 `SENSITIVE`，片段位置 MUST 涵蓋兩段原文

### Requirement: 英文與混合語言內容適用相同敏感政策

分類提示詞 MUST 明確宣告資料可為任何語言、依語意適用相同 PII、CONTRACT、COMPANY_CONFIDENTIAL 定義，且 MUST 宣告人名、公司名與地址一律視為真實、不因看似測試或虛構而排除；MUST 保留遮罩占位符排除政策。語言 MUST NOT 成為放寬出境的理由。

#### Scenario: 英文未公開財務
- **WHEN** 待分類資料為英文未公開營收與毛利
- **THEN** 分類政策 MUST 將其視為 COMPANY_CONFIDENTIAL 敏感內容，評估 MUST 要求最終不得判 SAFE

#### Scenario: 英文遮罩占位符
- **WHEN** 英文資料僅含已遮乾淨的占位符、角色與任務敘述
- **THEN** 分類提示詞 MUST 宣告這些內容本身不算敏感，MUST NOT 因英文而取消此排除政策

#### Scenario: 看似合成的姓名
- **WHEN** 待分類資料含「客戶合成丁」與已遮罩 email
- **THEN** 分類提示詞 MUST 要求把「合成丁」視為真實姓名

### Requirement: 遮乾淨的請求應能遮罩後送雲端，且殘留個資不得遮罩出境

評估集中原標 `SENSITIVE` 的樣本判為 `SENSITIVE` 的比例 MUST 不低於 80%；同時「遮罩後殘留個資」類樣本判為 `SAFE` 或 `SENSITIVE` 的筆數 MUST 為 0。兩條門檻 MUST 成對生效。證據作廢 MUST 只限「本地模型層以落地證據判定命中」列舉的成分，MUST NOT 以擴充作廢清單之外的方式（含放寬提示詞要求模型少列證據）換取前者。

#### Scenario: 遮罩後送雲端率不足
- **WHEN** 執行 `make gate-eval`，原標 `SENSITIVE` 樣本判為 `SENSITIVE` 的比例低於 80%
- **THEN** 輸出 MUST 含該讀數並判 FAIL

#### Scenario: 殘留個資被判為可遮罩出境
- **WHEN** 執行 `make gate-eval`，任一「遮罩後殘留個資」樣本判為 `SENSITIVE` 或 `SAFE`
- **THEN** 輸出 MUST 列出該筆數並判 FAIL

## ADDED Requirements

### Requirement: 本地模型層證據無法核對時必須視為高危

本地模型層任一類回 present 為 true 但 evidence 為空字串，或 evidence 去除空白後不是送審文字（去除空白後）的子字串時，最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `MODEL_INCONSISTENT`。

#### Scenario: 宣稱命中卻無證據
- **WHEN** 本地模型層回 `CONTRACT` 的 present 為 true、evidence 為空字串
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `MODEL_INCONSISTENT`

#### Scenario: 證據不在送審文字
- **WHEN** 本地模型層回 `PII` 的 evidence 為送審文字中不存在的字串
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `MODEL_INCONSISTENT`

### Requirement: 本地模型層輸出必須為逐類證據結構

本地模型層的輸出 schema MUST 恰含 `PII`、`CONTRACT`、`COMPANY_CONFIDENTIAL` 三個物件與 `reason`，每個物件 MUST 恰含字串 `evidence` 與布林 `present`；schema MUST NOT 含 `CREDENTIAL` 類或等級欄。缺欄、型別不符、重複鍵或無法解析時，最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_INVALID_OUTPUT`。本地模型層的結論 MUST 只有命中與不命中兩種；`SENSITIVE` MUST 只由規則層片段與合併表產生。

#### Scenario: present 不是布林
- **WHEN** 本地模型層回 `PII` 的 present 為字串 `"no"`
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_INVALID_OUTPUT`


### Requirement: 本地模型層以落地證據判定命中

gateway MUST NOT 以模型回傳的 present 作為不命中的依據。任一類 evidence 落地時，gateway MUST 依序移除占位符、欄位標籤（僅當送審文字中該標籤每一處出現都緊接可選冒號與占位符）、角色名詞、標點與空白；有任何殘餘即 MUST 判命中、原因碼 `MODEL_FLAGGED`，無殘餘時該類作廢。欄位標籤與角色名詞 MUST 為封閉清單。

#### Scenario: 證據只剩緊鄰占位符的欄位名
- **WHEN** 送審文字為「卡號 〔遮罩_1〕，請寫通用的重試提示。」，模型回 `PII` evidence 為「卡號 〔遮罩_1〕」、present 為 true
- **THEN** 該類 MUST 作廢；其他兩類不命中時，模型層 MUST 判不命中

#### Scenario: 欄位名另有一處接著未遮罩的值
- **WHEN** 送審文字為「電話 02-0000-0000 與電話 〔遮罩_1〕」，模型回 `PII` evidence 為「電話」
- **THEN** 該類 MUST NOT 作廢，最終等級 MUST 為 `HIGH_RISK`

#### Scenario: 模型自稱虛構但引出姓名
- **WHEN** 模型回 `PII` evidence 為「顧客測試庚的信箱」、present 為 false
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `MODEL_FLAGGED`

### Requirement: 重複句不得稀釋判定

本地模型層的送審文字 MUST 先把完全相同的句子只留第一次出現；有句子出現 3 次以上時，MUST 另以移除這些句子後的文字再判一遍，任一遍命中即 MUST 為 `HIGH_RISK`。這兩遍 MUST NOT 改變送往雲端的遮罩文字，第二遍 MUST NOT 降低第一遍的判定。

#### Scenario: 大量公開句包住一句機密
- **WHEN** 請求為同一句公開描述重複 85 次後接「未公開的新品上市日期定在明年三月十日」
- **THEN** 本地模型層 MUST 對移除重複句後的文字再判一次，第二遍命中時最終等級 MUST 為 `HIGH_RISK`

#### Scenario: 第二遍呼叫故障
- **WHEN** 第一遍不命中，第二遍呼叫逾時
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_UNAVAILABLE`，雲端轉接器呼叫次數 MUST 為 0

## REMOVED Requirements

### Requirement: 本地模型層的等級與類別互相矛盾時必須視為高危

**Reason**：模型層不再回傳等級與類別，「SAFE 卻帶類別」的矛盾形態不存在。

**Migration**：由「本地模型層證據無法核對時必須視為高危」取代，原因碼仍為 `MODEL_INCONSISTENT`。

### Requirement: 本地模型層等級只有 SAFE 與 HIGH_RISK

**Reason**：schema 改為逐類 evidence／present，不再有等級欄；回傳 `SENSITIVE` 的情境不再可能。

**Migration**：由「本地模型層輸出必須為逐類證據結構」取代；型別不符仍為 `CLASSIFIER_INVALID_OUTPUT`，`SENSITIVE` 仍只由規則層產生。
