# 本機持久化記憶與會話欄

版本：v0.2

檔位：S（資料模型、契約、多輪歷史出境與跨元件架構）；主人：@yue083139；狀態：儲存及加密探針完成，定稿提案雙通道已閉環，契約草案 v0.2 已批准，按其引用 ADR 方案實作，實作評審已閉環，待全量門禁及負責人終審。
評審閉環否：提案紅隊＋架構均 CLEARED；產品實作紅隊 CLEARED，架構兩項修復原通道回驗 CLEARED；測試與門禁綠否：見 verification.md。
矩陣落點：eval/acceptance/matrix.yaml 的 M-073～M-076；探針完成不等於產品 covered。

1. 選 Redis 7.4.11、具名 volume、AOF always 與同連線 WAITAOF／代價：新增容器與維運，合成單筆實測 6.863 MiB／可被已確認寫入在 SIGKILL 或重建後消失證偽。
2. 選獨立會話主密鑰、HKDF＋Fernet 加密整份會話／代價：金鑰遺失即無法續聊，備份不含金鑰／可被磁碟含標題或訊息原文、錯金鑰仍可讀證偽。
3. 選同會話請求 ID、revision、單鍵 CAS 與完整結果先保存再回覆／代價：不確定生成結果須明示，不自動重送／可被重試重複寫入、刪除後晚到回答復活證偽。
4. 選最近最多 8 個完整輪次、總輸入最多 12,000 碼位，逐則及組裝後重新判定／代價：舊輪次退出上下文且分類成本增加／可被敏感歷史或助手還原原文出境、故障仍出境證偽。

## Why

負責人 2026-10-10 明確要求「實作長記憶任務卡」。本卡的記憶定義為同一會話的本機持久歷史與多輪上下文；跨會話個人偏好、摘要記憶及 RAG 不在範圍。模型選擇的瀏覽器偏好沿用已合入 #27 的行為，訊息仍不進瀏覽器持久儲存。

## What Changes

- gateway 保存各會話的標題、模型設定、順序、訊息、回答、風險與路由；刷新、gateway 重啟及保留 volume 的容器重建可恢復。
- 左側會話欄支援新增、最近更新排序、切換、手動改名及確認刪除；桌面可收合、窄螢幕為抽屜；草稿及進行中回答按會話 ID 隔離。
- 對話內容及標題只以加密 envelope 存入本機 Redis；不用雲端產生標題、摘要或嵌入。
- live 歷史保留至手動刪除；最多 128 會話、每會話 100 輪及 2 MiB 解密 JSON。受管備份保留 7 天，清理失敗回報錯誤，不宣稱立即物理抹除。
- 新會話入口由本機後端取歷史；客戶端只送當則、target、request_id、expected_revision，不可提供任意歷史。
- 每次選出的全部使用者與助手歷史先逐則重新判定，再重新判定完整 JSON 上下文以防跨輪組合與占位符碰撞；任一高危或故障整次 LOCAL／BLOCK、雲端零呼叫。
- Redis 故障、密文損毀、錯金鑰、容量滿或耐久確認失敗時固定拒絕會話操作；單則 /v1/chat 仍維持原語意。
- 同一 request_id 的相同已完成請求直接回已存結果；不同本文或 target 拒絕；已開始生成而結果未知者不自動再送雲端。

## Capabilities

### New Capabilities

- persistent-conversations：本機加密會話、多輪、列表／恢復與故障一致性。

### Modified Capabilities

- cloud-providers：OpenAI 單則與分頁記憶體限制限原入口，新會話歷史依本卡重判與合併遮罩；store=false、stream=false 保持。
- additional-cloud-providers：既有單則限制只適用 /v1/chat；新會話仍由 egress.dispatch 單一咽喉發送重新判定與遮罩後上下文。
- web-console：以本卡 MODIFIED delta 將單則前端與新增會話流程界線寫清；訊息及金鑰均不得進瀏覽器持久儲存。

## Impact

gateway、Web、Redis container／volume、資料 envelope v1、會話主密鑰管理、會話 API、ADR-0003、備份與回滾、驗收矩陣。正式契約與前端持久化規範在批准前不改；會話模型設定沿用批准的 Target schema。

## 驗收與開工條件

| 驗收 | 指令 | 期望 |
|---|---|---|
| 儲存候選與故障 | python probes/conversation_store_probe.py --output .tmp/store.json | passed=true、cleanup=passed |
| 加密隔離與損毀 | python probes/conversation_crypto_probe.py --output .tmp/crypto.json | 六項均 true |
| 固定 Redis SDK、CAS 及耐久確認 | python probes/conversation_redis_client_probe.py --output .tmp/client.json | passed=true、retries=0 |
| 會話欄、恢復、隔離與競態 | npm --prefix apps/web test -- Conversations.test.tsx | 0 failed |
| 寫入、重試、損毀與刪除 | uv run --project services/gateway pytest -q services/gateway/tests/test_conversations.py | passed |
| 歷史遮罩與故障零出境 | uv run --project services/gateway pytest -q services/gateway/tests/test_conversation_egress.py | passed，雲端呼叫 0 |
| 合併態門禁 | make gate | 全部通過；舊 gate-eval issue 的先前放行不自動沿用本卡 |

探針及完整可評審稿已產出。凍結契約增補見 contract-delta.md；提案雙通道閉環與負責人批准後才實作產品入口。
