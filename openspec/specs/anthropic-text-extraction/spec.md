# Claude 思考區塊相容修復（v0.1）

## Purpose

定義 Claude 完整文字回答的擷取與思考區塊隔離；保留必要欄位與完成狀態驗證，依已批准的雲端搜尋規格放行指定的搜尋工具區塊。

## Requirements

### Requirement: 完整回答只呈現文字區塊

系統 SHALL 對 end_turn 回應按型別擷取 text，驗證必要欄位，忽略 thinking 與 redacted_thinking；思考內容 SHALL 不進答案或日誌。

#### Scenario: 思考與多段文字混合
- **WHEN** 完整回應含合法 thinking／redacted_thinking 與多個 text
- **THEN** 未使用搜尋時依順序串接 text，只回非空文字，不含思考或其簽章；使用搜尋時按 cloud-web-search 擷取最後搜尋區塊後的文字與來源

#### Scenario: 純文字舊模型
- **WHEN** 完整回應僅含合法 text
- **THEN** 依原行為回傳文字

### Requirement: 非法或不完整回應仍拒絕

系統 MUST 拒絕未知或非搜尋工具區塊（僅放行 cloud-web-search 規定的 web_search server_tool_use 與 web_search_tool_result）、欄位缺失或型別錯誤、無非空文字、非 end_turn 與可見文字含完整金鑰，回固定 PROVIDER_ERROR。

#### Scenario: 不安全或畸形回應
- **WHEN** 回應含未知區塊、非搜尋工具或思考欄位缺失／型別錯誤
- **THEN** 回固定錯誤，不暴露區塊內容

#### Scenario: 僅思考或截斷
- **WHEN** 回應只含思考、空白 text，或 stop_reason 為 max_tokens
- **THEN** 不回部分答案，回固定錯誤
