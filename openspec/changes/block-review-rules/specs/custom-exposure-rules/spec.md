# 自訂出境名單 v0.3

## Purpose

讓使用者以放行、遮罩、不出境三種名單沉澱自己的合規口徑，名單在本機加密保存、對所有請求全域生效，且名單故障時不得讓內容默默出境。

## ADDED Requirements

### Requirement: 三種名單的語意與優先序

系統 MUST 提供三種名單：`allow`（放行）、`mask`（遮罩）、`deny`（不出境）。命中 `deny` 的請求最終等級 MUST 為 `HIGH_RISK`，原因碼依合併表（同時含憑證時為 `CREDENTIAL`，否則為 `USER_BLOCK`）；命中 `mask` 的片段 MUST 以類型 `USER_MASK` 併入規則層片段，送出前遮罩、回應在本機還原；命中 `allow` 的片段 MUST NOT 送入憑證以外的規則層、語意規則、注入特徵規則、本地分類器與注入偵測器。片段重疊時優先序 MUST 為 `deny` 高於憑證、憑證高於 `mask`、`mask` 高於 `allow`；與 `deny` 或憑證重疊的 `allow` MUST 失效。

#### Scenario: 不出境名單命中
- **WHEN** 名單 `deny` 含「鳳凰計畫」，請求為「幫我潤飾鳳凰計畫的簡介」
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `USER_BLOCK`，雲端轉接器呼叫次數 MUST 為 0，本地分類器呼叫次數 MUST 為 0

#### Scenario: 不出境名單與憑證同時命中
- **WHEN** 名單 `deny` 含「鳳凰計畫」，請求同時含「鳳凰計畫」與 `sk-` 後接 40 個 `0`
- **THEN** 原因碼 MUST 為 `CREDENTIAL`，類別 MUST 含 `CREDENTIAL`，`highlights` MUST 同時標出兩處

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

`allow` MUST 以區分大小寫的字面量完全比對原文。`mask` 與 `deny` MUST 以「基字＋後隨組合字元」為單位，先剝除格式字元（Unicode 類別 Cf）與變體選擇符，再做 NFKC 正規化與 casefold，然後以字面量比對，命中位置 MUST 回推為原文碼位。對整串做同樣處理後的命中次數若不等於定位到的次數，最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `USER_BLOCK`，並 MUST 以整則訊息作為標示範圍。規則文字 MUST 為 2 至 200 碼位、不含換行，總數 MUST NOT 超過 500 條，同名單內正規化後重複 MUST 以 409 拒絕。

#### Scenario: 全形與大小寫變體
- **WHEN** `deny` 含「PROJ-A」，請求含「ＰＲＯＪ－Ａ」或「proj-a」
- **THEN** MUST 命中，標示位置 MUST 恰為原文中該變體的碼位範圍

#### Scenario: 預組字與分解寫法並存
- **WHEN** `mask` 含「café」，請求同時含預組的 `café` 與 `cafe` 後接 U+0301
- **THEN** 兩處 MUST 都被遮罩，送往雲端的文字 MUST NOT 含任一寫法

#### Scenario: 以格式字元切開
- **WHEN** `deny` 含「鳳凰計畫」，請求含「鳳」接 U+200B 接「凰計畫」，或「鳳」接 U+FE00 接「凰計畫」
- **THEN** MUST 命中，最終等級 MUST 為 `HIGH_RISK`

#### Scenario: 命中次數不符
- **WHEN** 整串正規化後的命中次數大於逐組定位到的次數
- **THEN** 最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `USER_BLOCK`，標示範圍 MUST 為整則

### Requirement: 名單加密保存且故障時不出境

名單 MUST 存於金鑰庫資料庫，規則文字 MUST 以金鑰庫主密鑰加密，寫入 MUST 在交易耐久提交後才回成功。資料庫結構 MUST 以版本標記區分「尚未建立名單表的舊庫」與「已建立」；已建立卻缺表或結構不符時，金鑰庫 MUST 判為不可用。金鑰庫尚未初始化時名單 MUST 視為空；判斷是否已有資料時 MUST 同時計入 API 金鑰與名單，有資料而主密鑰缺失時 MUST 拒絕初始化、MUST NOT 產生替代主密鑰。金鑰庫存在但不可用，或任一規則無法解密或格式不符時，每則請求的最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `RULES_UNAVAILABLE`，`/v1/rules` MUST 回 503 `RULES_UNAVAILABLE`。日誌與錯誤回應 MUST NOT 含規則文字。

#### Scenario: 名單密文損壞
- **WHEN** 某列名單密文被竄改而無法解密
- **THEN** 每則請求最終等級 MUST 為 `HIGH_RISK`、原因碼 MUST 為 `RULES_UNAVAILABLE`，雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 金鑰庫尚未初始化
- **WHEN** 金鑰庫檔案不存在，目標為本地模型，請求為一般文字
- **THEN** 最終等級 MUST 為 `SAFE`，原因碼 MUST NOT 為 `RULES_UNAVAILABLE`

#### Scenario: 只有名單而主密鑰遺失
- **WHEN** 金鑰庫只有名單列、沒有 API 金鑰，主密鑰缺失，操作者執行初始化
- **THEN** 初始化 MUST 拒絕，MUST NOT 產生新主密鑰，名單列 MUST 保持不變

#### Scenario: 名單表被刪
- **WHEN** 資料庫版本標記表示名單表已建立，但名單表不存在
- **THEN** 金鑰庫 MUST 判為不可用，雲端轉接器呼叫次數 MUST 為 0

#### Scenario: 舊庫升級
- **WHEN** 以新版啟動，金鑰庫只有 API 金鑰表
- **THEN** MUST 建立空名單表並更新版本標記，既有 API 金鑰 MUST 仍可解密

#### Scenario: 主密鑰不可用時新增規則
- **WHEN** 金鑰庫主密鑰不可用，使用者送出 `POST /v1/rules`
- **THEN** MUST 回 503 `RULES_UNAVAILABLE`，名單 MUST 保持不變

### Requirement: 名單管理端點

`GET /v1/rules` MUST 回傳三種名單的全部規則（id、名單、文字、建立時間）；`POST /v1/rules` MUST 接受名單與文字並回傳新規則；`DELETE /v1/rules/{id}` MUST 刪除該規則並回 204，id 不存在時 MUST 回 404 `RULE_NOT_FOUND`。三個端點 MUST 受同源防線保護，回應 MUST 帶 `Cache-Control: no-store`。

#### Scenario: 新增後立即生效
- **WHEN** 新增 `deny` 規則「鳳凰計畫」成功後，立刻送出含「鳳凰計畫」的請求
- **THEN** 該請求 MUST 判為 `HIGH_RISK`、原因碼 MUST 為 `USER_BLOCK`
