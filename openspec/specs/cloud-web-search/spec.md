# 雲端連網搜尋規格（v0.2）

## Purpose

定義三家雲端生成請求使用官方搜尋工具的範圍、最終文字與安全來源擷取、工具不支援時的單次降級，以及網頁答案下方的來源外連呈現。

## Requirements

### Requirement: 三家生成請求帶搜尋工具

當既有風險路由允許出境（SAFE 或 SENSITIVE）時，gateway SHALL 經 egress.dispatch 對所選 OpenAI、Gemini 或 Claude 的生成請求附上該家官方搜尋工具；模型清單與連線測試 MUST NOT 附工具。HIGH_RISK 與判定故障 MUST 維持零雲端呼叫。本需求取代 additional-cloud-providers「固定錯誤與文字輸出」中的「拒絕工具」，僅限本卡所列搜尋工具。

#### Scenario: SAFE 與 SENSITIVE 帶工具
- **WHEN** SAFE 或 SENSITIVE 訊息選任一家雲端模型
- **THEN** 生成請求含該家搜尋工具欄位；SENSITIVE 本體只含 masked 文字

#### Scenario: 判定故障零出境
- **WHEN** 分類 exception、timeout、輸出無法解析或判為 HIGH_RISK
- **THEN** 三家雲端 GET 與 POST 呼叫次數為零

### Requirement: 最終文字與來源擷取

gateway SHALL 接受搜尋工具產生的區塊或項目，只回最終文字；SHALL 擷取引用來源為 `sources`（https、去重、最多 20 筆、title 最多 300 字），不合格來源捨棄；MUST 拒絕未知區塊、非搜尋工具、pause_turn 與含完整金鑰的答案或來源。本需求取代 anthropic-text-extraction「拒絕未知或工具區塊」，僅限 server_tool_use（web_search）與 web_search_tool_result。

#### Scenario: Claude 搜尋前置句
- **WHEN** Claude 回 text、server_tool_use、web_search_tool_result、帶引用 text，stop_reason=end_turn
- **THEN** 答案只含最後搜尋區塊之後所有 text 區塊的文字，sources 為這些區塊的引用來源

#### Scenario: 不合格來源
- **WHEN** 來源 URL 為 `javascript:`、`http:`、主機名為空、含空白或超長
- **THEN** 該筆被捨棄，其餘來源與答案照常回傳

#### Scenario: 非雲端路由
- **WHEN** 路由為 LOCAL 或 BLOCK
- **THEN** sources 為空陣列

### Requirement: 不支援工具的單次降級

生成請求帶工具而上游回 HTTP 400 時，gateway SHALL 以相同模型與內容、不帶工具重送恰一次；其他錯誤 MUST NOT 重送。本需求取代 additional-cloud-providers「固定錯誤與文字輸出」中的「不重試」，僅限此 400 情形。

#### Scenario: 400 降級
- **WHEN** 帶工具的生成請求回 400，重送成功
- **THEN** 回答成功、sources 為空、總生成 POST 為 2

#### Scenario: 其他錯誤不重送
- **WHEN** 帶工具的生成請求回 401、429、5xx 或逾時
- **THEN** 固定 502 PROVIDER_ERROR，總生成 POST 為 1

### Requirement: 前端來源呈現

前端 SHALL 在答案下列出 sources 為外部連結（新分頁、`rel="noopener noreferrer nofollow"`、純文字標題）；回應中任一來源 URL 非 https 字串時 MUST 視整則為無效回應。

#### Scenario: 顯示來源
- **WHEN** 回應含兩筆來源
- **THEN** 顯示兩個外連，空陣列時不顯示來源區塊

### Requirement: OpenAI 來源缺失修復

OpenAI 開啟搜尋時 SHALL 強制使用搜尋工具、要求回傳 action.sources，並於 egress 選定的訊息後附固定網頁來源要求。SHALL 優先採答案引用，並以實際檢索到的 URL 補充 sources；MUST NOT 為沒有 URL 的資料源偽造連結。400 降級 SHALL 移除固定搜尋附句與搜尋專用欄位；此句取代「不支援工具的單次降級」中相同內容的要求，僅限移除這項固定附句，原始使用者訊息或 masked 訊息不變。

#### Scenario: 檢索來源未出現在答案引用
- **WHEN** OpenAI 答案無 url_citation，但搜尋 action.sources 有兩個合法 https 網址
- **THEN** sources 含這兩個網址，標題為主機名；既有驗證、去重與筆數限制維持

#### Scenario: 只有時間資料源
- **WHEN** 上游僅有沒有 URL 的時間資料源
- **THEN** 不自行製造來源 URL，sources 保持空；不能宣稱來源驗收通過
