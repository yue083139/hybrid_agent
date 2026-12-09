# 本地回答思考過程分欄摺疊 v1.1

## 1 提案與驗收
- [x] 1.1 提案輪雙通道（紅隊＋架構）派單並收斂；負責人批准 `contracts/openapi.yaml` 差異（檔頭版本與批准註記同批改）。
  - 提案輪：紅隊 CLEARED（1M 截斷落點）、架構 CLEARED（3m）；藥方落 v1.1，開方 agent 定點回驗兩通道皆 CLEARED；契約差異負責人 2026-12-05 原話「批准契約差異」
- [x] 1.2 先寫永久驗收（`services/gateway/tests/test_local_thinking.py`、契約測試、`apps/web/src/Thinking.test.tsx`），記錄原碼紅燈。

## 2 實作
- [x] 2.1 `OllamaClient.answer` 不帶 `think`、回傳正文與思考；`structured` 不變（D1）。
- [x] 2.2 `ChatResponse.thinking` 與不變量、截斷；`dispatch` 本地帶思考、雲端為 null；契約差異（D2）。
- [x] 2.3 思考不進上下文、不記日誌的負例（D3）。
- [x] 2.4 前端 `parseChat` 驗證與 `ChatResult` 摺疊區塊、樣式（D4）。
  - 測試替身 `test_conversation_egress.py`、`test_merge_routing.py`、`test_semantic_rules.py`、`test_local_answer_deadline.py` 的假 `answer` 只改回傳型別為 `LocalAnswer`
- [x] 2.5 矩陣新增 M-094、M-095（原擬 M-087、M-088，與 #36 撞號，合併 dev 時改號）。

## 3 驗證與交付
- [x] 3.1 合併態全量 `make gate`，貼原樣輸出。
- [x] 3.2 真棧實錄：`make dev` 下以合成問題問本地模型，確認思考收合、正文乾淨。
  - 2026-12-05：`make dev` 因本機 `vault.db` 已被 PR #36 分支升到 `user_version=1`，本分支（dev 基線）照設計拒用，未動使用者金鑰庫；改以 gateway 程式本體＋暫存金鑰庫對真本機 Ollama（qwen3:4b、雲端停用）實錄：`status 200 route LOCAL seconds 9.1`、`answer_chars 113 thinking_chars 769`、正文不以思考開頭。介面摺疊由 `Thinking.test.tsx` 守；負責人本機驗證需待 #36 合入、本分支解衝突後
  - 2026-12-05 #36 合入、本分支併入 dev（646ce18）後補 `make dev` 介面實錄（瀏覽器、qwen3:4b、合成問題）：`details.thinking` 存在、預設收合、摘要「思考過程」、思考 1451 字、位於正文之前，正文為一句乾淨回答；截圖因瀏覽器擷取逾時未取得
- [x] 3.3 實作輪雙通道評審並收斂，回填 proposal 首屏。
  - 實作輪：紅隊 CLEARED（0 發現；變異實驗因權限未跑，以讀碼推論）、架構 CLEARED（0 發現）
