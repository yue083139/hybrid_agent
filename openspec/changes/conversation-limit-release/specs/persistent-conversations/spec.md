## MODIFIED Requirements

### Requirement: 加密、限額與不確定結果

系統 MUST 依 design 的獨立會話金鑰及 envelope v1 保存加密標題、模型設定與訊息。密鑰不可用、錯密鑰、ID 綁定不符、密文損毀或未知資料版本 MUST 固定拒絕，不清空資料或自動換金鑰。live 紀錄 SHALL 保留至手動刪除；受管備份 SHALL 依 7 天政策在備份或啟動時清理，清理失敗 MUST 明示。

#### Scenario: 讀取損毀或金鑰不可用
- **WHEN** 任一資料驗證或金鑰取得失敗
- **THEN** 回固定 503，會話內容不得呈現或用於生成，原密文保持

#### Scenario: 未確認寫入不得生成
- **WHEN** reservation 或 started 的 Redis 寫入／同連線 WAITAOF 失敗
- **THEN** 固定回錯誤，不呼叫雲端或假裝保存成功

#### Scenario: 已開始生成而結果未知
- **WHEN** 相同 request_id 已 started 但 lease 逾期且未保存完成結果
- **THEN** 明示 REQUEST_OUTCOME_UNKNOWN，不以相同 ID 自動再生成或重複新增使用者訊息

#### Scenario: 保存完成結果撞會話上限
- **WHEN** 已 started 的輪次保存結果時，因會話容量上限確定未寫入（HISTORY_LIMIT）
- **THEN** 該輪立即標為失敗並記 HISTORY_LIMIT、不保存回答，清除進行中預約；API 回 HISTORY_LIMIT，會話可立即接受新請求，相同 request_id 重送回原錯誤且不重新生成
