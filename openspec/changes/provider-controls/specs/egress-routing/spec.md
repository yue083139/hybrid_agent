# 出境路由規格 delta v0.3（provider-controls；以 override-three-choices v0.3 同名 MODIFIED 為底，須在其後歸檔）

## MODIFIED Requirements

### Requirement: 路由必須依最終風險等級與使用者選擇決定

`SAFE` MUST 路由至使用者選定的雲端供應商並送原文；`SENSITIVE` MUST 只送遮罩後文字；`HIGH_RISK` MUST 依設定路由至本地模型回答或拒絕，MUST NOT 呼叫任何雲端轉接器；使用者選定本地模型時 MUST 一律本地回答（不受高危處置設定為拒絕的影響）、不呼叫雲端轉接器；本地模型不可用時 MUST 改為拒絕並附原因碼 `LOCAL_UNAVAILABLE`。經 human-exposure-review 有效人工覆寫的請求，最終等級 MUST 已依覆寫的 `mode` 重算為 `SAFE` 或 `SENSITIVE`，並依上述規則路由；規則層辨識到的憑證片段在任一 `mode` 下 MUST 一律遮罩。使用者選定的雲端目標經 provider-controls 停用，或控制設定不可用時，MUST 先於上述路由拒絕（停用 409 `PROVIDER_DISABLED`、不可用 503 `PROVIDER_CONTROLS_UNAVAILABLE`），不論最終等級與是否附有效覆寫，不產生 `route`、不本地回答，雲端轉接器呼叫次數 MUST 為 0。

#### Scenario: 高危請求不出境
- **WHEN** 最終等級為 `HIGH_RISK`，且雲端目標未停用、控制設定可用
- **THEN** 雲端轉接器的呼叫次數 MUST 為 0，回應的路由欄位 MUST 為 `LOCAL` 或 `BLOCK`

#### Scenario: 判定器故障時不出境
- **WHEN** 本地模型層拋出例外，且請求未附有效人工覆寫（不論是否附了缺 `mode` 或不符的 `override`）
- **THEN** 雲端轉接器的呼叫次數 MUST 為 0

#### Scenario: 被降級的雲端請求
- **WHEN** 使用者選定 `anthropic`（未停用），最終等級為 `HIGH_RISK`、設定為本地回答
- **THEN** 回應 `route` MUST 為 `LOCAL`，`requested_provider` MUST 為 `anthropic`

#### Scenario: 拒絕設定下使用者選本地模型
- **WHEN** 高危處置設定為 `BLOCK`，使用者選定 `ollama`，最終等級為 `HIGH_RISK`
- **THEN** 回應 `route` MUST 為 `LOCAL`、`answer` MUST 非 null，雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 會話路徑在拒絕設定下選本地模型
- **WHEN** 高危處置設定為 `BLOCK`，會話請求選定 `ollama`，合併後等級為 `HIGH_RISK`
- **THEN** 該輪 `route` MUST 為 `LOCAL`，本地回答 MUST 在會話租約下執行，雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 人工覆寫後出境
- **WHEN** 原判 `HIGH_RISK`（`MODEL_FLAGGED`），請求附有效人工覆寫（`mode=MASK_ALL`），原文含一個 email
- **THEN** 雲端轉接器 MUST 被呼叫一次且收到的文字 MUST NOT 含該 email，回應 `route` MUST 為 `CLOUD_MASKED`、`reason_code` MUST 為 `USER_OVERRIDE`

#### Scenario: 停用的雲端目標先於路由拒絕
- **WHEN** `anthropic` 已停用，使用者選定 `anthropic`，最終等級為 `HIGH_RISK`、設定為本地回答（或附有效人工覆寫）
- **THEN** 回 409 `PROVIDER_DISABLED`，不產生 `route`、不本地回答，雲端轉接器與本地回答呼叫次數 MUST 皆為 0
