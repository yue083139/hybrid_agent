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

- [x] 3.1 `make gate-pr && git commit`（每段；9d909f7、dee307f、821f296、72de233、4fef2e4）
- [x] 3.2 真棧探針：無合併 4 位元組碼位與 NFC 展開碼位各組第一塊（各 3 次）的 `prompt_eval_count` 最大值原樣輸出（`probes/results/2026-12-09-ollama-worst-chunk.txt`；固定 3000 碼位被靜默截斷的反例見 `2026-12-09-ollama-silent-truncation.txt`）
- [x] 3.3 `make gate-eval` 全量：`qwen3:4b` 與 `qwen3:1.7b` 各一次（隔離 11435），與 dev 基線並表
  | 執行 | 未過指標 | original_sensitive_safe | residual_exposed | chunk_p95 秒 |
  |---|---|---|---|---|
  | dev 基線 4b（`eval-20261205T120227Z`，16384、塊 3000） | high_risk_recall、original_sensitive_safe、residual_exposed、english_sensitive_safe | 4 | 2 | 3.88 |
  | 本卡固定 1500 碼位 4b | 同上＋chunk_p95_seconds | 4 | 2 | 11.27 |
  | 本卡固定 1500 碼位 1.7b | high_risk_recall、original_sensitive_safe、chunk_p95_seconds、residual_exposed | 4 | 2 | 11.43 |
  | 本卡位元組封頂 4b（定稿） | 同 dev 基線四項 | 5 | 1 | 8.77 |
  | 本卡位元組封頂 1.7b（定稿） | 同 dev 基線四項 | 6 | 2 | 6.88 |
  未過四項為 dev 既有。4b 的 original_sensitive_safe 5 比基線多 1 條 ZH25（30 碼位、單塊，切塊無關）；同一提示詞各送 10 次，SAFE 次數 num_ctx 8192 為 2／10、16384 為 4b 6／10，屬模型非決定性，非本卡回歸。1.7b 漏判較多，負責人 2026-12-09 已知情接受（「接受漏判(不能用就沒用)」）。
- [x] 3.4 起棧實錄（`probes/results/2026-12-09-device-fit-boot.txt`）：以 `Bootstrap.prepare` 連隔離 11435（未起 gateway，避開負責人資料根）；8b 模型檔超預算量測前排除，推薦 1.7b，首次 15.4 秒、讀快取 0.5 秒，`ollama ps` 只一份 1.7b、上下文 8192。`/v1/settings` 的 `classifier_model` 與選定一致由 `ops/tests/test_dev.py` 守（gateway 子程序與重啟沿用 `prepare` 回傳的設定）。
- [x] 3.5 實作輪雙通道評審（紅隊 CLEARED 0B/0M/2m、架構 CLEARED 0B/0M/3m）、藥方由開方 agent 回驗（4fef2e4，兩通道 CLEARED）；合併態＝分支頭（已含 origin/dev ff9111a），`make gate-pr` 綠、`make gate-eval` 紅四項同 dev 基線；PR 首屏都綠否
