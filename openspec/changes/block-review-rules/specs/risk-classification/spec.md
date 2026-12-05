# 風險分類規格 delta v0.3

## MODIFIED Requirements

### Requirement: 判定器故障時預設不出境

本地模型層發生例外、逾時、非 2xx 回應、輸出無法解析、值不在列舉內，或回報讀入的 token 數接近上下文上限而疑似截斷時，最終等級 MUST 為 `HIGH_RISK`，原因碼 MUST 可辨識為判定器故障；請求未附 human-exposure-review 定義的有效人工覆寫時，MUST NOT 有任何程式路徑在判定器故障時產出 `SAFE` 或 `SENSITIVE`。

#### Scenario: 本地模型逾時
- **WHEN** Ollama 在逾時門檻內未回應
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_UNAVAILABLE`

#### Scenario: 本地模型回傳列舉外的等級
- **WHEN** Ollama 回傳的 JSON 中等級為 `LOW`
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_INVALID_OUTPUT`

#### Scenario: 疑似截斷
- **WHEN** Ollama 回報的 `prompt_eval_count` 不小於 `num_ctx` 減 1024
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `CLASSIFIER_TRUNCATED`

#### Scenario: 覆寫不符時故障仍不出境
- **WHEN** 本地分類器逾時，請求附 `override` 但 `acknowledged_reason` 為 `MODEL_FLAGGED`
- **THEN** MUST 回 409 `OVERRIDE_STALE`，雲端轉接器呼叫次數 MUST 為 0

## ADDED Requirements

### Requirement: 名單與逐則標記併入合併表

合併表 MUST 依序判定：名單不可讀或金鑰庫不可用（`RULES_UNAVAILABLE`）、憑證（`CREDENTIAL`）、紅標或 `deny` 命中（`USER_BLOCK`）、注入特徵規則、超長輸入、語意規則、本地分類器、注入偵測器。`allow` 名單與 `ALLOW` 標記的片段 MUST 在送入憑證以外各層之前換成不帶原文的中性占位符；`mask`、`deny` 名單與 `MASK`、`BLOCK` 標記的片段 MUST 與規則層片段一同遮罩後才送入語意規則與本地模型層；注入特徵規則 MUST 掃描只替換放行片段的原文，使遮罩片段內夾帶的注入語句仍被攔下。所有確定性層（憑證、紅標、`deny`、注入特徵、語意規則）MUST 在決定原因碼之前全部算完，使 `highlights` 涵蓋每一個命中，而不只是第一個命中。

#### Scenario: 同時命中多層
- **WHEN** 請求同時含 API 金鑰形狀與「合約付款條款每月 30 萬元」
- **THEN** 原因碼 MUST 為 `CREDENTIAL`，`highlights` MUST 同時含 `source` 為 `RULE` 與 `SEMANTIC` 的 `BLOCK` 項目

#### Scenario: 放行片段不進本地模型
- **WHEN** `allow` 含「鳳梨酥禮盒」，請求為「鳳梨酥禮盒的文案幫我改短」
- **THEN** 本地分類器與注入偵測器收到的文字 MUST NOT 含「鳳梨酥禮盒」
