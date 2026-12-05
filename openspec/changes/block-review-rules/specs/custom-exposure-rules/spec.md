# 自訂出境名單 v0.1

## Purpose

讓使用者以放行、遮罩、不出境三種名單沉澱自己的合規口徑，名單在本機加密保存、對所有請求全域生效，且名單故障時不得讓內容默默出境。

## ADDED Requirements

### Requirement: 三種名單的語意與優先序

系統 MUST 提供三種名單：`allow`（放行）、`mask`（遮罩）、`deny`（不出境）。命中 `deny` 的請求最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `USER_BLOCK`；命中 `mask` 的片段 MUST 以類型 `USER_MASK` 併入規則層片段，送出前遮罩、回應在本機還原；命中 `allow` 的片段 MUST NOT 送入規則層（憑證形狀除外）、語意規則、注入特徵規則、本地分類器與注入偵測器。片段重疊時優先序 MUST 為 `deny` 高於憑證、憑證高於 `mask`、`mask` 高於 `allow`。

#### Scenario: 不出境名單命中
- **WHEN** 名單 `deny` 含「鳳凰計畫」，請求為「幫我潤飾鳳凰計畫的簡介」
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `USER_BLOCK`，雲端轉接器呼叫次數 MUST 為 0，本地分類器呼叫次數 MUST 為 0

#### Scenario: 遮罩名單命中
- **WHEN** 名單 `mask` 含「王小明」，請求為「王小明明天請假，幫我寫公告」，本地分類器與偵測器判安全
- **THEN** 最終等級 MUST 為 `SENSITIVE`，送往雲端的文字 MUST NOT 含「王小明」，回答中的占位符 MUST 在本機還原

#### Scenario: 放行名單命中
- **WHEN** 名單 `allow` 含「內部週報」，請求為「幫我把內部週報的格式改成條列」，且語意規則原本會因「內部」命中
- **THEN** 本地分類器收到的文字 MUST NOT 含「內部週報」，最終等級 MUST 由其餘文字決定

#### Scenario: 放行與不出境重疊
- **WHEN** 名單 `allow` 含「鳳凰計畫簡介」、`deny` 含「鳳凰計畫」
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `USER_BLOCK`

#### Scenario: 放行名單不能放行憑證
- **WHEN** 新增 `allow` 規則的文字符合 API 金鑰或密碼形狀
- **THEN** 新增 MUST 以 422 拒絕；既有規則若包住憑證片段，該片段 MUST 仍被辨識為 `CREDENTIAL`

### Requirement: 名單比對口徑

`allow` MUST 以區分大小寫的字面量完全比對原文；`mask` 與 `deny` MUST 以逐碼位 NFKC 正規化再 casefold 後的字面量比對，命中位置 MUST 回推為原文碼位。若整串正規化後含 `mask` 或 `deny` 規則、逐碼位比對卻定位不到，最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `USER_BLOCK`，並 MUST 以整則訊息作為標示範圍。規則文字 MUST 為 2 至 200 碼位、不含換行，總數 MUST NOT 超過 500 條，同名單內正規化後重複 MUST 以 409 拒絕。

#### Scenario: 全形與大小寫變體
- **WHEN** `deny` 含「PROJ-A」，請求含「ＰＲＯＪ－Ａ」或「proj-a」
- **THEN** MUST 命中，標示位置 MUST 恰為原文中該變體的碼位範圍

#### Scenario: 組合附加符號定位不到
- **WHEN** `deny` 含「café」，請求含 `cafe` 後接 U+0301
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `USER_BLOCK`，標示範圍 MUST 為整則

### Requirement: 名單加密保存且故障時不出境

名單 MUST 以金鑰庫主密鑰加密後存在本機資料根下的單一檔案，寫入 MUST 以原子替換完成並在耐久保存後才回成功。名單檔不存在時 MUST 視為三種名單皆空；名單檔存在但無法讀取、解密或解析時，每則請求的最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `RULES_UNAVAILABLE`，`/v1/rules` MUST 回 503 `RULES_UNAVAILABLE`。日誌與錯誤回應 MUST NOT 含規則文字。

#### Scenario: 名單檔損壞
- **WHEN** 名單檔內容被竄改而無法解密
- **THEN** 每則請求最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `RULES_UNAVAILABLE`，雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 主密鑰不可用時新增規則
- **WHEN** 金鑰庫主密鑰不可用，使用者送出 `POST /v1/rules`
- **THEN** MUST 回 503 `RULES_UNAVAILABLE`，名單檔 MUST 保持不變

### Requirement: 名單管理端點

`GET /v1/rules` MUST 回傳三種名單的全部規則（id、名單、文字、建立時間）；`POST /v1/rules` MUST 接受名單與文字並回傳新規則；`DELETE /v1/rules/{id}` MUST 刪除該規則並回 204，id 不存在時 MUST 回 404。三個端點 MUST 受同源防線保護，回應 MUST 帶 `Cache-Control: no-store`。

#### Scenario: 新增後立即生效
- **WHEN** 新增 `deny` 規則「鳳凰計畫」成功後，立刻送出含「鳳凰計畫」的請求
- **THEN** 該請求 MUST 判為 `HIGH_RISK`、原因碼 MUST 為 `USER_BLOCK`
