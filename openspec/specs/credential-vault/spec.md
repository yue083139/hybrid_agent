# 加密金鑰庫規格

## Purpose

定義已交付的本機加密金鑰庫、主密鑰信任與故障停用、竄改拒絕以及 API 與日誌不回顯金鑰，並保留作業系統金鑰圈不可用時的拒絕服務行為。

## Requirements

### Requirement: API 金鑰必須加密儲存且明文不得離開 gateway

gateway MUST 以主密鑰加密儲存各雲端供應商的 API 金鑰；任何 API 回應、錯誤訊息與日誌 MUST NOT 含金鑰全文，列表 MUST 只回是否已設定、末四碼與更新時間。

#### Scenario: 寫入後列出
- **WHEN** 使用者寫入 `openai` 的金鑰後呼叫 `GET /v1/keys`
- **THEN** 回應 MUST 含 `configured: true` 與末四碼，MUST NOT 含金鑰全文

#### Scenario: 日誌不含金鑰
- **WHEN** 寫入一把金鑰並擷取該期間全部日誌
- **THEN** 日誌 MUST NOT 含該金鑰全文

### Requirement: 密文被竄改或主密鑰不符時必須拒絕

讀取金鑰時密文驗證失敗 MUST 拋出可辨識錯誤並 MUST NOT 回傳任何明文；主密鑰不可取得時金鑰庫 MUST 停用，MUST NOT 退回明文儲存。

#### Scenario: 竄改密文
- **WHEN** 資料庫中的密文被改動一個位元組
- **THEN** 讀取 MUST 失敗且不回傳明文

#### Scenario: 無主密鑰來源
- **WHEN** 環境變數未設且 OS 金鑰圈不可用
- **THEN** 金鑰端點 MUST 回 503，資料目錄中 MUST NOT 出現主密鑰或明文金鑰

### Requirement: 主密鑰後端不可信或暫時故障時必須停用而非重建

`keyring` 後端不在白名單時 MUST 視為不可用；讀取主密鑰拋出例外時金鑰庫 MUST 停用，MUST NOT 產生新主密鑰。正常啟動 MUST 只讀金鑰；初次建立與已有資料採用 MUST 經 secure-key-persistence 的顯式設定，既有密文的主密鑰缺失或不符時 MUST 拒絕新增、覆寫與重建。

#### Scenario: 後端暫時故障
- **WHEN** 讀取主密鑰時 `keyring` 拋出例外
- **THEN** 金鑰端點 MUST 回 503，且 MUST NOT 寫入新主密鑰

#### Scenario: 明文檔案後端
- **WHEN** `keyring` 選到的後端不在白名單
- **THEN** 金鑰庫 MUST 停用並回 503


#### Scenario: 既有金鑰庫缺失主密鑰
- **WHEN** API 密文已存在但目前主密鑰不可取得或不符
- **THEN** 金鑰端點回 503，舊資料保留，沒有新主密鑰或混入密文

### Requirement: 格式錯誤的寫入不得回顯金鑰

`/v1/keys` 系列端點的請求格式驗證失敗時，回應 MUST NOT 含請求本體中的金鑰。

#### Scenario: 欄位名打錯
- **WHEN** 對 `PUT /v1/keys/openai` 送出 `{"apikey": <金鑰>}`
- **THEN** 回應狀態 MUST 為 422，回應本體 MUST NOT 含該金鑰

### Requirement: API 金鑰成功回覆必須代表已耐久保存

API 金鑰寫入／刪除 MUST 完成耐久 transaction 且關閉資料庫資源後才回成功；失敗 MUST 固定回不可用且不回顯本文，不在停止服務時才 flush。

#### Scenario: 已成功後強制停止
- **WHEN** 合成 API 金鑰寫入回成功後立即強制停止服務，再用原主密鑰重開
- **THEN** 仍能由既有解密入口讀到相同金鑰，不要求再填
