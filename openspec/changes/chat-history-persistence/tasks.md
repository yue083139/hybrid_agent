版本：v0.2

## 0. 提案定稿前置

- [x] 0.1 新增 probes/conversation_store_probe.py，只用合成資料及本卡專用容器／volume；比較候選部署成本，驗證正常重啟、異常終止、容器重建、磁碟／容量故障與備份還原，原樣輸出存 probes/results/。
- [x] 0.2 依探針定儲存、耐久保證、加密及金鑰不可用行為、資料／備份保留期限與上下文限額；新增待批准 ADR 並更新四件套，所有阻塞未決項寫死後才送審。
- [x] 0.3 提會話 API、資料版本與多輪入口契約草案，核對本卡 additional-cloud-providers delta 與 N1 單則限制的適用範圍；協調既有 web-console change 的分頁要求，S 檔紅隊＋架構提案一輪及負責人批准後才改 contracts/ 或同步正式主規格。

## 1. 先寫驗收

- [x] 1.1 新增 test_conversations.py：隔離、順序、冪等、併發、密鑰／損毀／ID 綁定、寫入與耐久確認故障、started 未知結果、限額及刪除中完成；保存未實作的紅測試輸出。
- [x] 1.2 新增 test_conversation_egress.py：逐則與完整上下文重新判定、助手原文遮罩、跨輪映射碰撞、高危／任一判定或保存故障零出境、完整輪次限額及超限提示；捕獲假上游請求作負例，保存紅測試輸出。
- [x] 1.3 新增 Conversations.test.tsx：會話欄、抽屜、新增／切換／改名／刪除、刷新恢復、模型設定隔離、延遲回答歸屬、保存錯誤與不寫瀏覽器持久儲存；保存紅測試輸出。

## 2. 實作

- [x] 2.1 依 ADR 落 Redis 固定 digest、noeviction、AOF／同連線 WAITAOF、獨立金鑰初始化、volume、envelope v1、7 天備份清理及回滾文件；專用真棧探針通過且不碰既有資料。
- [x] 2.2 落會話儲存、同源 API、冪等與刪除競態保護；test_conversations.py 全部 passed。
- [x] 2.3 落本機上下文組裝與逐則安全判定，僅經 egress 出境；test_conversation_egress.py 及既有架構、遮罩、搜尋與 fail-closed 測試全部 passed。
- [x] 2.4 落會話欄及恢復流程；Conversations.test.tsx 與型別檢查通過；批准後更新 apps/web/CLAUDE.md，make sync-agents 後 gate-agents 通過。

## 3. 收尾

- [x] 3.1 真棧重開舊會話續聊、容器重建、寫入失敗及備份還原實錄；負責人實測桌面／窄螢幕會話欄，附延遲、容量與分類成本。
- [ ] 3.2 實作 PR 跑 S 檔雙通道一輪，永久探針與開方回驗閉環；合併態 make gate 全綠後更新 M-073～M-076 的證據與覆蓋狀態。
