版本：v0.2

## MODIFIED Requirements

### Requirement: 三家雲端單則文字回答

gateway MUST 在既有風險路由允許出境時透過 egress.dispatch 呼叫所選 Gemini 或 Anthropic，使用金鑰庫該家金鑰與帳號模型清單；不得發送原始敏感文字或未列出的模型 ID；僅允許 cloud-web-search 規定的官方搜尋工具，其他工具不得發送。既有 `/v1/chat` 流程 MUST 只送當則，不發送對話歷史。只有另經批准的會話入口 SHALL 使用本機後端取回的歷史，並 MUST 依 persistent-conversations 在每次出境前重新逐則判定及遮罩；任一高危或判定故障 MUST 使整次雲端呼叫零次。

#### Scenario: 敏感內容遮罩與本地還原
- **WHEN** 使用者選 Gemini 或 Anthropic 並送含合成個資的訊息，分類為 SENSITIVE
- **THEN** SDK 僅收到 masked 內容，回應占位符本機還原，route=CLOUD_MASKED

#### Scenario: 分類故障與高危零出境
- **WHEN** 使用者選任一家雲端但分類 exception、timeout、輸出無法解析或判為 HIGH_RISK
- **THEN** 路由只 LOCAL 或 BLOCK，所有雲端 GET 與 POST 呼叫次數為零

#### Scenario: SAFE 與無效模型
- **WHEN** SAFE 訊息指定未列出的模型
- **THEN** 返回固定 502 PROVIDER_ERROR，不發任何生成 POST；既有單則入口清單中的有效模型只送當則

#### Scenario: 批准會話入口的歷史出境
- **WHEN** 使用者經另經批准的會話入口續聊，當則與送出範圍內的使用者及助手歷史均完成本機安全判定
- **THEN** 雲端只收到可出境且已重新遮罩的上下文，所有原有模型、金鑰及工具約束繼續適用

### Requirement: 前端選型與請求隔離

前端 SHALL 提供 Ollama、OpenAI、Gemini、Claude（Anthropic），雲端選型動態載入、選模型後送出；設定頁每家使用該家已儲存金鑰測連線，金鑰輸入送出後立即清空且只呈現末四碼。既有 `/v1/chat` 前端流程 MUST 不附歷史、不建立持久會話；另經批准的會話流程 SHALL 由本機後端保存及取回訊息，並依 persistent-conversations 使用歷史。兩種流程的前端 MUST NOT 將金鑰或訊息寫入瀏覽器持久儲存。

#### Scenario: 跨供應商回應交錯
- **WHEN** 使用者快速切換 Gemini 與 Claude，較早清單或連線回應稍後返回
- **THEN** 舊回應不可覆寫新家狀態，parser 驗證 provider 符合當次請求，不可用錯家模型送出

#### Scenario: 當則與重試
- **WHEN** 既有單則流程模型清單失敗後重新載入，使用者選有效模型發出第二則訊息
- **THEN** 只傳當則 message 與所選 provider／model，不附歷史，不持久化金鑰或訊息

#### Scenario: 會話續聊與前端儲存邊界
- **WHEN** 使用者於另經批准的會話流程恢復舊會話並送出新訊息
- **THEN** 歷史與持久紀錄由本機後端管理，前端不提交任意歷史、不持久保存金鑰或訊息，不改既有單則流程語意
