# 本地回答思考過程分欄摺疊 v1.1

## 1 提案與驗收
- [ ] 1.1 提案輪雙通道（紅隊＋架構）派單並收斂；負責人批准 `contracts/openapi.yaml` 差異（檔頭版本與批准註記同批改）。
  - 提案輪：紅隊 CLEARED（1M 截斷落點）、架構 CLEARED（3m）；藥方落 v1.1，交開方 agent 定點回驗
- [x] 1.2 先寫永久驗收（`services/gateway/tests/test_local_thinking.py`、契約測試、`apps/web/src/Thinking.test.tsx`），記錄原碼紅燈。

## 2 實作
- [x] 2.1 `OllamaClient.answer` 不帶 `think`、回傳正文與思考；`structured` 不變（D1）。
- [x] 2.2 `ChatResponse.thinking` 與不變量、截斷；`dispatch` 本地帶思考、雲端為 null；契約差異（D2）。
- [x] 2.3 思考不進上下文、不記日誌的負例（D3）。
- [x] 2.4 前端 `parseChat` 驗證與 `ChatResult` 摺疊區塊、樣式（D4）。
  - 測試替身 `test_conversation_egress.py`、`test_merge_routing.py`、`test_semantic_rules.py`、`test_local_answer_deadline.py` 的假 `answer` 只改回傳型別為 `LocalAnswer`
- [x] 2.5 矩陣新增 M-087、M-088。

## 3 驗證與交付
- [ ] 3.1 合併態全量 `make gate`，貼原樣輸出。
- [ ] 3.2 真棧實錄：`make dev` 下以合成問題問本地模型，確認思考收合、正文乾淨。
- [ ] 3.3 實作輪雙通道評審並收斂，回填 proposal 首屏。
