# 任務：device-fit-classifier v0.1

## 0. 提案

- [x] 0.1 探針：`probes/ollama_footprint_probe.py`（4b、1.7b）、`probes/ollama_ctx_switch_probe.py`，結果入 `probes/results/2026-12-09-*`
- [x] 0.2 負責人 2026-12-09 原話入 proposal：「先降上下文 跟卸載」「做程序減負…」「好 照這個做 評審完直接實作」
- [ ] 0.3 提案輪雙通道評審（紅隊＋架構）閉環

## 1. 驗收先行（先紅後綠）

- [ ] 1.1 `services/gateway/tests/test_classifier_context.py`：`num_ctx` 8192、截斷線 7168／7167、塊長 1500 步距 1300、塊邊界合約條款案、`keep_alive` 為 `"10m"`、本機回答 2999／3001 碼位的 `num_ctx`（M-170～M-173）
- [ ] 1.2 同檔：重新載入逾時 ⇒ `HIGH_RISK`／`CLASSIFIER_UNAVAILABLE`、`/v1/chat` 與會話路徑雲端 0 次（M-171）
- [ ] 1.3 `ops/tests/test_device_fit.py`：推薦 1.7b、明示不覆寫且提示、只量已安裝、快取命中零載入、digest 變更重量、無 `nvidia-smi` 只看延遲、ratio 越界回預設（M-174、M-175）
- [ ] 1.4 `ops/tests/test_dev.py:63` 預載斷言改 `"10m"`／8192；gateway 子程序環境帶所選模型（M-174）
- [ ] 1.5 `services/gateway/tests/test_architecture.py`：`src/` 不含 `nvidia-smi`、`device_fit`（M-176）

## 2. 實作

- [ ] 2.1 `ollama_client.py`：`CLASSIFIER_NUM_CTX`、`LOCAL_LONG_NUM_CTX`、`KEEP_ALIVE`，截斷線推導，本機回答選上下文
- [ ] 2.2 `risk.py`：`CHUNK`／`OVERLAP` 常數
- [ ] 2.3 `ops/dev.py`：`OLLAMA_CONTEXT_LENGTH` 8192、預載 `"10m"`／8192、呼叫裝置適配、`development_env` 帶模型
- [ ] 2.4 新檔 `ops/device_fit.py`
- [ ] 2.5 文件：`docs/workflow.md:63`、`README.md` 起棧段

## 3. 驗證

- [ ] 3.1 `make gate-pr && git commit`（每段）
- [ ] 3.2 真棧探針：最壞 1500 個 4 位元組碼位的 `prompt_eval_count` 原樣輸出
- [ ] 3.3 `make gate-eval` 全量：`qwen3:4b` 與 `qwen3:1.7b` 各一次（隔離 11435），與 dev 基線並表
- [ ] 3.4 `make dev` 真起棧實錄：裝置適配輸出與 `/v1/settings` 的 `classifier_model`
- [ ] 3.5 實作輪雙通道評審、藥方回驗；合併態全量 `make gate`；PR 首屏都綠否
