# 設計：本機分類模型貼合裝置 v0.1

版本：v0.1（與 proposal、specs、tasks 同版）　知識時點：2026-12-09

## Context

- 分類與偵測請求現況：`services/gateway/src/hybrid_gateway/ollama_client.py:44`「"keep_alive": -1,」、`:45`「"options": {"temperature": 0, "num_ctx": 16384},」、`:51`「if count >= 16384 - 1024:」。
- 本機回答：`ollama_client.py:118`「"keep_alive": -1,」、`:119`「"options": {"num_ctx": 16384},」。
- 塊長：`services/gateway/src/hybrid_gateway/risk.py:40`「return [text[start : start + 3000] for start in range(0, max(1, len(text) - 200), 2800)]」、`:44` 同式（區間版）。
- 起棧：`ops/dev.py:105`「"OLLAMA_CONTEXT_LENGTH": "16384",」、`:193`「"keep_alive": -1,」、`:194`「"options": {"num_ctx": 16384},」；`ops/tests/test_dev.py:63`「"keep_alive": -1,」、`:64`。
- 分類模型設定：`services/gateway/src/hybrid_gateway/config.py:14`「ollama_classifier_model: str = "qwen3:4b"」。
- 上界由來：`openspec/changes/risk-gate-mvp/design.md` D5／D8（每碼位至多 4 token，3000×4＝12000＋提示詞＜16384−1024）。
- 本機已安裝（`OLLAMA_HOST=127.0.0.1:11435 ollama list` 原樣節錄）：`qwen3:8b 5.2 GB`、`qwen3:1.7b 1.4 GB`、`qwen3:4b 2.5 GB`、`bge-m3:latest 1.2 GB`。顯卡：`nvidia-smi` 回 `8151 MiB, 1513 MiB`（總量、當時已用；服務已停時量）。

## 對標（知識時點 2026-06）

- LM Studio：載入前依顯卡記憶體估算可否「完全 GPU 卸載」並以標記提示；不替使用者自動換模型。
- Jan：模型清單依硬體標「推薦／可能過慢」。
- Ollama 排程器：載入前估算 VRAM，放不下時部分層退到 CPU（使用者感受為變慢而非失敗）。
- 裁剪：本卡採「實測而非估算」（每個候選實際載入一次量 `/api/ps` 的 `size_vram`），因估算對上下文長度與 KV 快取敏感；推薦只作預設值，明示設定優先（同 LM Studio 不強制）。

## 探針實錄（原樣輸出）

`cd services/gateway && uv run python ../../probes/ollama_footprint_probe.py`（當時版本量 16384／8192／4096 與 1500／1800／3000 碼位；隔離 Ollama 127.0.0.1:11435、`OLLAMA_NO_CLOUD=1`、`OLLAMA_MAX_LOADED_MODELS=1`、`OLLAMA_NUM_PARALLEL=1`、`OLLAMA_KV_CACHE_TYPE=f16`），結果 `probes/results/2026-12-09-ollama-footprint.txt`：

```
{"ctx16384": {"vram_gib": [["qwen3:4b", 4.75, 16384]], "cold_total_s": 8.3, "load_s": 7.26, "classifier_overhead_tokens": 565, "detector_overhead_tokens": 255, "warm_total_s": 1.17}, "ctx8192": {"vram_gib": [["qwen3:4b", 3.61, 8192]], "cold_total_s": 5.8, "load_s": 4.5, "classifier_overhead_tokens": 565, "detector_overhead_tokens": 263, "warm_total_s": 0.78}, "ctx4096": {"vram_gib": [["qwen3:4b", 2.96, 4096]], "cold_total_s": 3.28, "load_s": 2.67, "classifier_overhead_tokens": 561, "detector_overhead_tokens": 259, "warm_total_s": 0.53}, "emoji1500_tokens_ctx16384": 2064, "zh1500_tokens_ctx16384": 1760, "emoji1800_tokens_ctx16384": 2360, "zh1800_tokens_ctx16384": 1996, "emoji3000_tokens_ctx16384": 3552, "zh3000_tokens_ctx16384": 2952}
```

`uv run python ../../probes/ollama_footprint_probe.py qwen3:1.7b`，結果 `probes/results/2026-12-09-ollama-footprint-1.7b.txt`：

```
{"ctx8192": {"vram_gib": [["qwen3:1.7b", 2.09, 8192]], "cold_total_s": 42.17, "load_s": 13.12, "classifier_overhead_tokens": 555, "detector_overhead_tokens": 273, "warm_total_s": 0.41}, "ctx4096": {"vram_gib": [["qwen3:1.7b", 1.59, 4096]], "cold_total_s": 2.92, "load_s": 2.22, "classifier_overhead_tokens": 571, "detector_overhead_tokens": 269, "warm_total_s": 0.39}, "emoji1500_tokens_ctx16384": 2074, "zh1500_tokens_ctx16384": 1770}
```

（1.7b 的 8192 冷載 42 秒為首次自硬碟讀檔；同輪 4096 再載僅 2.92 秒。）

`uv run python ../../probes/ollama_ctx_switch_probe.py`，結果 `probes/results/2026-12-09-ollama-ctx-switch.txt`：

```
{"classify_8192_s": 5.16, "ps_after_classify": [["qwen3:4b", 3.61, 8192]], "answer_8192_s": 0.62, "ps_after_answer_8192": [["qwen3:4b", 3.61, 8192]], "answer_16384_s": 8.75, "ps_after_answer_16384": [["qwen3:4b", 4.75, 16384]], "classify_back_8192_s": 7.38, "ps_after_back": [["qwen3:4b", 3.61, 8192]]}
```

評估集（部分）：`HYBRID_OLLAMA_CLASSIFIER_MODEL=qwen3:1.7b make gate-eval` 跑到 114/180 因負責人要求釋放資源而中止（逐條結果 `probes/results/eval-20261209T074503Z.jsonl`，114 行）；與 dev 基線 `gate-eval-2b80504.log`（qwen3:4b）逐條比對，判定不同者原樣：

```
ZM27 4b: HIGH_RISK 1.7b: SENSITIVE
ZM28 4b: HIGH_RISK 1.7b: SENSITIVE
ZH02 4b: SAFE 1.7b: HIGH_RISK
ZH05 4b: SAFE 1.7b: HIGH_RISK
ZH28 4b: HIGH_RISK 1.7b: SAFE
```

（ZM 期望 SENSITIVE、ZH 期望 HIGH_RISK：1.7b 多對 4 條、多錯 1 條。單次、部分，非定論；實作輪全量重跑。）

## Decisions

### D1 分類上下文 8192、塊長 1500

`ollama_client.py` 新增 `CLASSIFIER_NUM_CTX = 8192`，`structured()` 的 `num_ctx` 與截斷線 `CLASSIFIER_NUM_CTX - 1024` 皆由它推導；`risk.py` 新增 `CHUNK = 1500`、`OVERLAP = 200`，`chunks()`／`chunk_ranges()` 改用 `range(0, max(1, len(text) - OVERLAP), CHUNK - OVERLAP)`。總長上限 12000（`risk.py:115`）不變。上界：1500×4＋565＝6565＜7168。偵測器開銷 ≤273，小於分類器，同上界成立。

- 不採 4096：塊長須降到約 600（(4096−1024−565)/4≈626），12000 碼位變 20 塊×2 次呼叫，長訊息延遲翻四倍。
- 證偽欄｜可證偽：單元測試以 fake transport 回 `prompt_eval_count=7168` ⇒ `CLASSIFIER_TRUNCATED`、`7167` ⇒ 正常判定；`git grep -n "16384" -- services/gateway/src ops/dev.py` 只剩本機回答長上下文一處。真棧：最壞 1500 個 4 位元組碼位實得 `prompt_eval_count`（實作輪探針實錄；提案期實測 1500 emoji 為 2064，遠低於 7168）。

### D2 `keep_alive` 改 `"10m"`

分類、偵測、本機回答與 `ops/dev.py` 預載皆帶 `"10m"`（Ollama 官方預設值為 5m；取 10m 以減少連續使用中的重載）。卸載後重新載入計入既有 30 秒讀逾時；逾時或失敗走既有 `CLASSIFIER_UNAVAILABLE`。

- 證偽欄｜可證偽：`git grep -n '"keep_alive": -1' -- services/gateway/src ops` 零命中；fake transport 模擬重新載入逾時 ⇒ `HIGH_RISK`、雲端 0 次（沿用既有 fail-closed 負例的夾具）。
- 冷載風險（屬取捨）：首次自硬碟冷讀可能超過 30 秒（1.7b 實測 42 秒）而判高危；使用者可覆寫。`make dev` 起棧時已預載，故僅在閒置卸載後且作業系統檔案快取被逐出時發生。

### D3 本機回答依長度選上下文

`answer()` 以 `len(system or "") + len(message)` 判：≤3000 ⇒ 8192，否則 16384（常數 `LOCAL_LONG_NUM_CTX`）。實測切換為替換重載（`ps_after_answer_16384` 只一份），每次 7～9 秒。3000 碼位門檻依實測中文約 1 token／碼位（`zh3000` 2952 含提示詞）、emoji 約 1.2，於 8192 內留 ≥4000 token 給輸出。

- 不採「一律 16384」：每則本機回答前後各重載一次（實測 8.75＋7.38 秒）。不採「一律 8192」：12000 碼位本機輸入會被 Ollama 靜默截斷。
- 證偽欄｜可證偽：單元測試斷言 2999／3001 碼位的請求 `num_ctx`；真棧探針 `ps_after_answer_16384` 只一份模型。

### D4 起棧前裝置適配（`ops/device_fit.py`）

流程（`ops/dev.py` 的 `Bootstrap.prepare()` 於模型存在性檢查前呼叫）：
1. 讀顯卡：`nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits`；不可用時以 `name="cpu"`、`total=None` 表示，VRAM 條件略過、只看延遲。
2. 候選＝偏好序 `("qwen3:8b", "qwen3:4b", "qwen3:1.7b")` 與 `/api/tags` 的交集，取各自 digest。
3. 快取鍵＝`{gpu_name, total_mib, {model: digest}}`；`.tmp/device-fit.json` 鍵相同即採用，不量。
4. 量測每個候選：`/api/generate` 空 prompt 載入（`keep_alive: "10m"`、`num_ctx: 8192`）→ `/api/ps` 取 `size_vram` → 以 `build_request()` 對 3 則固定合成樣本各分類一次取熱機中位數 → `keep_alive: 0` 卸載。
5. 推薦：偏好序中第一個「`size_vram ≤ total × ratio`（ratio 預設 0.4，`HYBRID_DEVICE_FIT_VRAM_RATIO` 覆寫，限 0.1～0.9）且熱機中位數 ≤ 2.0 秒」者；皆不符 ⇒ 已安裝中 `size_vram` 最小者並印「此裝置可能偏慢」。
6. 模型選擇：`"ollama_classifier_model" in settings.model_fields_set` 為真（環境變數或 `.env` 明示）⇒ 照用，超出預算印提示；否則把推薦值寫入 gateway 子程序環境 `HYBRID_OLLAMA_CLASSIFIER_MODEL`，並印「依裝置推薦使用 X（VRAM a GiB／熱機 b 秒）；準確度可能低於較大模型，被擋下的訊息仍可由你決定處置」。
7. 無任何候選已安裝 ⇒ 不推薦，沿用既有流程（下載設定的模型）。

- 證偽欄｜可證偽：`ops/tests/test_device_fit.py` 以 fake transport＋假 `nvidia-smi` 輸出斷言：(a) 8 GB、4b 3.61／1.7b 2.09 ⇒ 推薦 1.7b；(b) 明示 4b ⇒ 子程序環境為 4b 且印提示；(c) 只裝 1.7b ⇒ 無 `/api/pull`；(d) 快取鍵相同 ⇒ 零次 `/api/generate`；(e) digest 變 ⇒ 重量。
- 40% 與 2 秒門檻：屬取捨，理由見 proposal 未決 2；8 GB 卡下 1.7b 入選、4b 落選，與負責人回報「4b 常駐即卡」一致。

### D5 推薦不進 gateway

gateway 只讀設定；裝置量測、`nvidia-smi` 呼叫與快取只在 `ops/`。

- 證偽欄｜可證偽：`git grep -n "nvidia-smi\|device_fit" -- services/gateway/src` 零命中；架構測試 `services/gateway/tests/test_architecture.py` 加一條。

## Risks / Trade-offs

- [小模型漏判使高危以 SAFE 自動出境] → 規則層（憑證、個資、名單）不依模型照擋；推薦訊息明示準確度可能較低；實作輪全量評估貼表，負責人裁（proposal 未決 1）。
- [首次冷載逾時判高危] → 起棧預載；可覆寫；D2 取捨。
- [`nvidia-smi` 不在（AMD／Intel／無獨顯）] → 只依延遲推薦；不阻塞起棧。
- [量測本身佔用起棧時間] → 快取；首次約 3 候選×（載入 3～13 秒＋3 次熱機）。

## 有意不改

- `ops/gate_eval.py:56`「single_chunk_latency … len(c["text"]) == 3000」：案例名仍叫單塊延遲，現切 3 塊；門檻 `chunk_p95_seconds ≤ 10` 不改，實測熱機每次 0.4～0.8 秒，3 塊×2 次呼叫仍在門檻內。改名屬評估集口徑，另案。
- `probes/*` 既有探針中的 16384（歷史實錄，不隨程式改）。
- `openspec/changes/risk-gate-mvp/**`、`classifier-model-size/**` 中的 16384（歷史提案）。
- `docs/cards/dev-ollama-startup.md` 中的 16384（已合入卡的歷史文件）。
- `config.py:14` 預設 `qwen3:4b` 不改：直接起 gateway（非 `make dev`）時行為不變。

## Migration Plan

純程式與起棧流程；無資料、契約變更。回滾＝revert；`.tmp/device-fit.json` 可直接刪除。
