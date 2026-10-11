版本：v0.1

## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: API 金鑰成功回覆必須代表已耐久保存

API 金鑰寫入／刪除 MUST 完成耐久 transaction 且關閉資料庫資源後才回成功；失敗 MUST 固定回不可用且不回顯本文，不在停止服務時才 flush。

#### Scenario: 已成功後強制停止
- **WHEN** 合成 API 金鑰寫入回成功後立即強制停止服務，再用原主密鑰重開
- **THEN** 仍能由既有解密入口讀到相同金鑰，不要求再填
