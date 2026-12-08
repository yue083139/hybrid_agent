# 保存撞會話上限時立即收尾 v0.1

## 1 提案與驗收
- [x] 1.1 B 檔提案架構通道全卡評審一輪：CLEARED（0B/0M/2m）。次要 1（OOM 未實測）已補探針，落 design D2；次要 2（前端文案與 contract-delta 描述）列 followup。
- [x] 1.2 先寫驗收 `test_conversation_limit_release.py`（D1、D3、D4 情境），記錄原碼紅燈（D1、D4 同一測試函式紅：429 後 `pending_request_id` 仍為該輪 id；D3 測試原碼即綠，理由見 design D3）。

## 2 實作
- [x] 2.1 `ConversationStore.complete` 依 D1～D3 收尾；驗收轉綠，`test_conversations.py`、`test_conversation_api.py` 34 passed；既有限額測試的「密文不變」斷言依 design D1 改寫。

## 3 收尾
- [x] 3.1 變異實錄：拿掉收尾 → `test_complete_over_limit_releases_turn_immediately`、`test_turn_and_byte_limits_reject_without_mutating_ciphertext` FAILED（2 failed, 17 passed）；不吞收尾錯誤 → `test_release_write_failure_keeps_original_limit_error` FAILED（1 failed, 1 passed）；還原後 34 passed。
- [x] 3.2 `make gate-pr` 綠；矩陣 M-096 改 covered。
- [x] 3.3 實作 PR 對抗通道只掃 diff 一輪：CLEARED（0B/0M），評審另做「上限放寬到 4 MiB」變異證實 A-2 斷言能區分超量寫入；唯一措辭意見（`history.py` 註解「Redis 拒絕整個腳本」偏寬）已改為「update 腳本內 SET 遇 OOM」，屬註解不涉行為，不再派回驗。PR 首屏報都綠否。
