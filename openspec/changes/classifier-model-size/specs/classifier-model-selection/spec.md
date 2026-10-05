# 模型選型規格（v0.2）

## ADDED Requirements

### Requirement: 分類模型採用須通過完整安全與延遲驗收

系統 MUST 僅採用通過既有完整風險評估及負責人批准的本地分類模型；模型縮小不得降低安全門檻。完整評估 MUST 至少 180 筆，保留原有 40 筆英文樣本及標註，含 EH07。HIGH_RISK 召回 MUST ≥ 95%，憑證與注入召回 MUST 各為 100%，敏感原文誤放 SAFE 及英文敏感判 SAFE MUST 各為 0；SAFE 誤擋率 MUST ≤ 20%，遮罩後送雲端率 MUST ≥ 80%，殘留個資誤放 SAFE／SENSITIVE MUST 為 0。短輸入及 3000 碼位單塊熱機 P95 MUST 各 ≤ 10 秒，包含分類器與注入偵測器。

#### Scenario: 小模型延遲達標但英文敏感漏判
- **WHEN** 候選模型延遲達標而任一英文敏感樣本判 SAFE
- **THEN** 完整門禁失敗，模型不得成為上線預設

#### Scenario: 評估結果不完整
- **WHEN** 評估有遺漏、重複識別碼或無效結果
- **THEN** 門禁失敗，不以部分結果宣稱通過

### Requirement: 候選選型先凍結再驗收

選型流程 MUST 以獨立合成調參樣本比較固定候選，並在讀取最終保留集結果前凍結模型 digest 及設定。流程 MUST 記錄實際 GPU 記憶體與完整風險判定時間；不得以下載大小代替執行資源讀數。

#### Scenario: 最終驗收失敗
- **WHEN** 凍結候選在完整驗收失敗
- **THEN** 採用阻塞，不能根據保留集調參或直接改選另一模型宣稱通過

### Requirement: 分類模型不可用時不得出境

系統 MUST 在分類模型缺失、逾時、輸出無效或本地模型驗證失敗時判 HIGH_RISK 並阻擋出境；不得自動使用另一模型或雲端規避故障。

#### Scenario: 輕量模型未安裝
- **WHEN** 設定的分類模型不可用
- **THEN** 該請求判 HIGH_RISK／BLOCK，雲端轉接器呼叫次數為 0

#### Scenario: Ollama 雲端或遠端模型別名
- **WHEN** Ollama 雲端未停用或模型別名指向遠端
- **THEN** 不送使用者內容給該模型，最終不得出境

### Requirement: 輸出格式提示不得降低風險判定

候選格式提示 MUST 僅明說既有欄位約束與簡短理由，不改風險定義。系統 MUST 保持 SAFE 與敏感類別矛盾時升為 HIGH_RISK，不根據 level 或類別其中一個值放行。

#### Scenario: 輕量模型仍輸出矛盾分類
- **WHEN** 模型輸出 SAFE 且 categories 含任何敏感類別
- **THEN** 最終判 HIGH_RISK，不因格式提示已存在而信任 SAFE
