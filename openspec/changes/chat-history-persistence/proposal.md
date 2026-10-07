# 本機持久化記憶與會話欄

檔位：S（資料模型、契約、多輪歷史出境與跨元件架構）；主人：@yue083139；狀態：已立卡、提案草案，尚未送審。
評審閉環否：未跑；測試與門禁綠否：見 verification.md。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-073、M-074、M-075、M-076，初始 uncovered。

1. 選本機後端保存會話與訊息／代價：增加儲存服務與資料保護／可被重啟後遺失紀錄證偽。
2. 選 Redis container 為優先候選／代價：AOF、volume、備份與容量成本／待真容器探針才能定稿。
3. 選左側會話欄＋重開續聊／代價：多請求狀態與併發處理／可被 A 會話回應寫入 B 證偽。
4. 選每次出境前重新檢查完整上下文／代價：分類時間及 token 成本／可被歷史敏感原文出境證偽。

## Why

負責人本次明確要求後端儲存庫讓記憶持久，並以會話欄區分不同會話、對齊現有雲端聊天介面。沿用既有具名 followup `chat-history-persistence`，避免重複立卡；現行重新整理即清空，且只發當則訊息，無法重開續聊。

## What Changes

- 本機 gateway 保存會話、使用者訊息、回答、風險與實際路由、模型選擇及順序；重新整理、gateway 重啟及儲存容器重建保留紀錄。
- 新增可收合的左側會話欄：新增、按最近更新排序、選取、手動改名、刪除並確認；窄螢幕改為抽屜。切換會話顯示各自紀錄及模型設定。
- 「記憶」本卡先定義為同一會話的持久化歷史與多輪上下文；跨會話個人偏好／自動摘要記憶不在本卡範圍。
- 會話預設標題由本機產生「新對話」加序號，使用者可改名；不另送雲端生成標題。
- Redis 是候選而非定案：探針比較持久性、容量、錯誤及部署成本；採用時須有磁碟持久化、具名 volume、避免逐出會話資料與備份還原流程。
- 原文與還原後答案只存本機，瀏覽器不保存訊息至 localStorage／IndexedDB；歷史內容含助手訊息均在出境前經安全判定與遮罩。
- 任何歷史內容高危或判定故障，整次請求改走 LOCAL／BLOCK，雲端呼叫零次；所有使用者內容出境仍只經 egress。
- 儲存失敗明示未保存，不假裝成功；重試不重複寫入；刪除的會話不被進行中請求復活。
- 先提會話 API、上下文與資料版本的契約草案及 ADR，取得批准後才更動凍結件與前端持久化規範。

## Capabilities

### New Capabilities

- `persistent-conversations`：本機會話儲存、切換、恢復、安全多輪上下文與故障行為。

### Modified Capabilities

- `additional-cloud-providers`：將單則／不保存訊息限制限定在既有 `/v1/chat` 及其介面流程；另經批准的會話入口可使用本機持久歷史，出境前須逐則重新判定及遮罩。金鑰保護、模型清單、來源防護與搜尋約束不變。修改草案見本卡同名 delta spec；正式主規格與契約待批准後才同步。
- `web-console` 尚在既有 change，沒有主規格可直接列 MODIFIED；定稿前須協調其「逐則同源請求與分頁記憶體」要求，將原流程與會話流程的適用範圍寫清。此次保留原稿作現行行為基線，不直接更改另一張卡。

## Impact

gateway 儲存與上下文組裝、前端會話欄、container 部署、契約與資料 schema、ADR、儲存資料忽略規則及驗收矩陣。模型卡若先完成，會話保存其批准的模型設定；兩卡各自評審與實作 PR。

## 驗收與開工條件

| 驗收 | 計畫指令 | 期望輸出 |
|---|---|---|
| 重啟、容器重建及備份還原 | `python probes/conversation_store_probe.py` | 持久化、還原及錯誤斷言全部通過 |
| 新增／切換／改名／刪除／窄螢幕／競態 | `npm --prefix apps/web test -- Conversations.test.tsx` | Tests passed，0 failed |
| 隔離、冪等、寫入失敗與刪除競態 | `uv run --project services/gateway pytest -q services/gateway/tests/test_conversations.py` | passed；不串會話、不復活已刪資料 |
| 歷史敏感資料遮罩、任一判定故障零出境 | `uv run --project services/gateway pytest -q services/gateway/tests/test_conversation_egress.py` | passed；敏感原文出境 0，高危雲端呼叫 0 |
| 合併態驗證 | `make gate` | 所有目標退出 0，評估集通過 |

探針與新增測試尚未存在。儲存選型、明文落盤保護、刪除／備份保留期限與上下文限額是阻塞定稿的工作項，由本卡主人決定並寫入 ADR；不交給評審員代定。完成後才派 S 檔提案雙通道一輪。
