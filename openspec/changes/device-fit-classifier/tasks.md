# 任務：device-fit-classifier v0.2

## 0. 提案

- [x] 0.1 探針：`probes/ollama_footprint_probe.py`（4b、1.7b）、`probes/ollama_ctx_switch_probe.py`、`probes/ollama_answer_budget_probe.py`，結果入 `probes/results/2026-12-09-*`
- [x] 0.2 負責人 2026-12-09 原話入 proposal（四句）
- [x] 0.3 提案輪雙通道評審：紅隊 NOT CLEARED（0B/3M/3m）、架構 NOT CLEARED（0B/2M/1m），v0.2 落藥方
- [x] 0.4 開方 agent 回驗 v0.2：紅隊 CLEARED、架構 CLEARED；followup 三條併入稿內
- [x] 0.5 負責人批准 `contract-delta.md`（阻塞 2.6～2.8；其餘可先做）

## 1. 驗收先行（先紅後綠）

- [x] 1.1 `services/gateway/tests/test_classifier_context.py`：分類 `num_ctx` 8192、截斷線 7168／7167、塊以 3000 碼位／6000 位元組成本封頂（六組字元覆蓋與重疊；實作輪改稿）、重疊區合約條款案、`keep_alive` `"10m"`（M-170、M-172）
- [x] 1.2 同檔：重新載入逾時 ⇒ `HIGH_RISK`／`CLASSIFIER_UNAVAILABLE`、`/v1/chat` 與會話路徑雲端 0 次（M-171）
- [x] 1.3 同檔：本機回答 2999／3001 碼位的 `num_ctx`；溢出（＝`num_ctx`）附提示、`num_ctx−1` 不附、`route` 仍 LOCAL；請求不含 `num_predict`（M-173）
- [x] 1.4 `ops/tests/test_device_fit.py`：design D4 證偽欄 (a)～(i)（M-174、M-175）
- [x] 1.5 `ops/tests/test_dev.py:63` 預載斷言改 `"10m"`／8192；`OLLAMA_CONTEXT_LENGTH` 8192（M-171）
- [x] 1.6 `services/gateway/tests/test_architecture.py`：`src/` 不含 `nvidia-smi`、`size_vram`、`"/api/ps"`；路由路徑不讀 `device-fit.json`（M-176）
- [x] 1.7 `services/gateway/tests/test_device_fit_setting.py`（M-177）；`apps/web/src/SettingsPage.test.tsx` 本機模型區（M-178）——契約批准後

## 2. 實作

- [x] 2.1 `ollama_client.py`：`CLASSIFIER_NUM_CTX`、`LOCAL_LONG_NUM_CTX`、`KEEP_ALIVE`，截斷線推導，本機回答選上下文與溢出提示
- [x] 2.2 `risk.py`：`CHUNK`／`OVERLAP`
- [x] 2.3 `ops/device_fit.py`：顯卡讀取、候選 GGUF 檢查、量測、快取（只存量測值）、推薦
- [x] 2.4 `ops/dev.py`：順序重排、`local_gguf()` 抽出共用、`model_copy` 單一設定、`development_env` 帶模型、`OLLAMA_CONTEXT_LENGTH` 8192、預載 `"10m"`／8192、讀比例檔
- [x] 2.5 文件：`docs/workflow.md:63`、`README.md` 起棧段
- [x] 2.6 `contracts/openapi.yaml`：依 `contract-delta.md`（批准後）
- [x] 2.7 gateway `device_fit_setting.py`＋`/v1/device-fit` 路由（批准後）
- [x] 2.8 `apps/web`：`api.ts` 解析、`SettingsPage.tsx` 本機模型區（批准後）

## 3. 驗證

- [ ] 3.1 `make gate-pr && git commit`（每段）
- [x] 3.2 真棧探針：無合併 4 位元組碼位與 NFC 展開碼位各組第一塊（各 3 次）的 `prompt_eval_count` 最大值原樣輸出（`probes/results/2026-12-09-ollama-worst-chunk.txt`；固定 3000 碼位被靜默截斷的反例見 `2026-12-09-ollama-silent-truncation.txt`）
- [ ] 3.3 `make gate-eval` 全量：`qwen3:4b` 與 `qwen3:1.7b` 各一次（隔離 11435），與 dev 基線並表
- [ ] 3.4 `make dev` 真起棧實錄：裝置適配輸出、`/v1/settings` 的 `classifier_model`、`ollama ps` 只一份模型
- [ ] 3.5 實作輪雙通道評審、藥方回驗；合併態全量 `make gate`；PR 首屏都綠否
