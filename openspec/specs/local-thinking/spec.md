# local-thinking Specification

## Purpose
本能力讓本地模型回答的思考過程與正文分開並可摺疊呈現，使回答易讀；後續輪次只以正文作為上下文，縮小出境面。

## Requirements

### Requirement: 本地回答必須把思考與正文分欄
系統 SHALL 在呼叫本地模型產生回答時不指定 `think`，並把模型回傳的 `message.thinking` 放入 `ChatResponse.thinking`、`message.content` 放入 `answer`。模型未回傳思考或回傳空字串時，`thinking` MUST 為 null。分類用的結構化呼叫 MUST 維持 `think:false`。

#### Scenario: 支援思考的模型
- **WHEN** 本地模型回傳 `thinking` 為非空字串、`content` 為正文
- **THEN** 回應的 `answer` MUST 只含正文，`thinking` MUST 為該思考字串

#### Scenario: 不回傳思考的模型
- **WHEN** 本地模型回應沒有 `thinking` 欄位
- **THEN** 回應的 `thinking` MUST 為 null，`answer` 照常

### Requirement: 思考欄位只在本地路由出現且有長度上限
`ChatResponse.thinking` MUST 為字串或 null；`route` 為 CLOUD、CLOUD_MASKED 或 BLOCK 時 MUST 為 null。字串長度 MUST NOT 超過 32000 字，超過時 gateway MUST 截斷保留前 32000 字。

#### Scenario: 雲端回應不帶思考
- **WHEN** 請求經雲端路由回答
- **THEN** 回應的 `thinking` MUST 為 null

#### Scenario: 超長思考
- **WHEN** 本地模型回傳 40000 字的思考
- **THEN** 回應的 `thinking` 長度 MUST 為 32000，請求 MUST 正常完成（單則 200、會話輪次保存），日誌 MUST NOT 含思考內容

### Requirement: 思考過程不得出境、不得記錄於日誌
本地回答的思考 MAY 隨會話輪次存入本機加密歷史，但 MUST NOT 進入任何後續輪次的上下文，MUST NOT 經任何雲端轉接器送出，MUST NOT 出現在日誌。

#### Scenario: 下一輪走雲端
- **WHEN** 會話上一輪為本地回答且帶思考，下一輪經雲端路由
- **THEN** 雲端轉接器收到的訊息 MUST NOT 含上一輪的思考文字，MUST 含上一輪的正文

### Requirement: 介面以預設收合的區塊呈現思考
介面 SHALL 在回應帶非空 `thinking` 時，於回答上方顯示標題為「思考過程」的可摺疊區塊，預設收合；內容 MUST 以純文字呈現，不解析 HTML。`thinking` 為 null 時 MUST NOT 顯示該區塊。

#### Scenario: 預設收合
- **WHEN** 使用者收到帶思考的本地回答
- **THEN** 介面 MUST 顯示收合的「思考過程」，正文直接可見；點擊後 MUST 展開思考內容

#### Scenario: 思考含 HTML 字元
- **WHEN** 思考內容含 `<img src=x onerror=alert(1)>`
- **THEN** 介面 MUST 以文字顯示，MUST NOT 產生 `img` 元素
