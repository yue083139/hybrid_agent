# 任務

## 0. 前置
- [x] 0.1 提案期探針 `probes/ollama_local_models_probe.py`（輸出 `probes/results/2026-12-11-ollama-local-models.txt`）
- [x] 0.2 提案輪雙通道評審（紅隊＋架構），v0.2 返修已落
- [x] 0.2a 開方 agent 回驗 v0.2（兩通道 CLEARED）
- [x] 0.3 負責人批准（2026-12-11「批准」） `contract-delta.md`

## 1. 先寫驗收
- [x] 1.1 `services/gateway/tests/test_local_models.py`：四條篩選各一負例、雲端未停用 503 且未呼叫 `/api/tags`、單一 `/api/show` 失敗只剔除該項、不呼叫 `/api/generate`／`/api/chat`／`/api/pull`、回應通過契約 schema（M-195）
- [x] 1.2 同檔：清單外遠端 `target.model` 送出 ⇒ 假 Ollama `/api/chat` 0 次、`route` BLOCK、`reason_code` LOCAL_UNAVAILABLE，附變異實錄（`is_local_model` 恆真 ⇒ 轉紅）；`_call` 改用共用判斷式後 `test_ollama_local_boundary.py` 不改仍綠（M-196）
- [x] 1.3 `apps/web/src/LocalModels.test.tsx`：兩頁下拉選項、目前值不在清單、讀取失敗狀態、無文字框、web 原始碼不含 `11434`／`api/tags`（M-197）

## 2. 實作
- [x] 2.1 `contracts/openapi.yaml` 依批准的 `contract-delta.md`
- [x] 2.2 gateway：`ollama_client.is_local_model()` 抽出、`/v1/local-models` 路由
- [x] 2.3 web：`api.ts` 解析器、兩頁 select、載入／失敗／重新載入

## 3. 驗證
- [x] 3.1 `make gate-pr`（1108／314／250 passed、gate-secrets 0 findings）
- [x] 3.2 實作輪雙通道評審（紅隊 CLEARED、架構 CLEARED）
- [x] 3.3 真棧實錄：`make dev` 後兩頁下拉選項（單獨執行，不與其他顯卡工作並行）
- [ ] 3.4 合併態全量 `make gate`（含 `gate-eval`，須負責人同意佔用顯卡的時段）
