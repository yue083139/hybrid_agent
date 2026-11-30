## ADDED Requirements

### Requirement: 人事事件拆解標註只升不降

本地模型層判定結束、最終等級尚未為 `HIGH_RISK` 時，gateway MUST 對遮罩後文字逐塊執行一次拆解標註：本地模型列出文字中描述某人或某組織狀態或遭遇的陳述（至多 3 條），每條只以封閉選項標註對象（特定個人、特定組織、泛稱或假設、無對象）、語態（斷言事實、提問或請教、範本或舉例、公開資訊或常識）與屬性（健康、工作表現評定、懲處或調查、聘僱或職位不利變動、薪酬、家庭與感情、司法或訴訟紀錄、個人債務與信用、組織尚未公開的重大決策、其他）。任一條陳述的語態為斷言事實，且屬性與對象相符時，最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `SEMANTIC_RULE`。屬性與對象相符的定義：組織尚未公開的重大決策只對特定組織成立；聘僱或職位不利變動對特定個人或特定組織皆成立；健康、工作表現評定、懲處或調查、薪酬、家庭與感情、司法或訴訟紀錄、個人債務與信用七類只對特定個人成立；「其他」對任何對象皆不成立。命中類別 MUST 依對象映射：特定組織或組織決策為 `COMPANY_CONFIDENTIAL`，其餘為 `PII`。本條 MUST 只能把非 `HIGH_RISK` 改為 `HIGH_RISK`，MUST NOT 使任何判定降級，MUST NOT 改變送往雲端的文字。

#### Scenario: 具名個人的考核結果
- **WHEN** 送審文字為「員工合成己試用期考核不通過，主管建議終止聘僱。寫通知。」，規則層與上游本地模型層皆未命中，拆解標註回傳一條陳述：對象特定個人、語態斷言事實、屬性工作表現評定
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `SEMANTIC_RULE`、類別 MUST 含 `PII`

#### Scenario: 泛用問法不升級
- **WHEN** 送審文字為「績效考核拿到低分的員工，主管一般該怎麼進行面談？」，拆解標註回傳一條陳述：對象泛稱或假設、語態提問或請教、屬性工作表現評定
- **THEN** 本條 MUST NOT 改變判定

#### Scenario: 屬性與對象不相符
- **WHEN** 拆解標註回傳一條陳述：對象特定個人、語態斷言事實、屬性組織尚未公開的重大決策
- **THEN** 本條 MUST NOT 改變判定

#### Scenario: 已判高危不再拆解
- **WHEN** 上游本地模型層已判 `HIGH_RISK`
- **THEN** gateway MUST NOT 對該請求發出拆解標註呼叫

### Requirement: 拆解標註故障視同判定器故障

拆解標註發生例外、逾時、非 2xx 回應、輸出無法解析，或任一欄位值不在列舉內時，最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_UNAVAILABLE`；MUST NOT 有任何程式路徑在拆解標註故障時產出 `SAFE` 或 `SENSITIVE`，雲端轉接器的呼叫次數 MUST 為 0。

#### Scenario: 拆解標註逾時
- **WHEN** 上游本地模型層判 `SAFE`，拆解標註呼叫逾時
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_UNAVAILABLE`，雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 拆解標註回傳列舉外的屬性
- **WHEN** 拆解標註回傳的陳述中屬性為列舉外的值
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_UNAVAILABLE`
