# 設計：本機分類模型貼合裝置 v0.2

版本：v0.2 定稿（與 proposal、specs、tasks、contract-delta 同版；回驗 followup 三條已併入 D4、D5、Migration Plan）　知識時點：2026-12-09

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

### D1 分類上下文 8192、塊以位元組成本封頂

`ollama_client.py` 新增 `CLASSIFIER_NUM_CTX = 8192`，`structured()` 的 `num_ctx` 與截斷線 `CLASSIFIER_NUM_CTX - 1024` 皆由它推導；`risk.py` 的 `chunk_ranges()` 改為貪婪切塊：每塊 ≤`CHUNK`＝3000 碼位，且各碼位 `char_cost()`（原樣與 NFC 後 UTF-8 位元組數取大）之和 ≤`CHUNK_BYTES`＝6000，相鄰塊重疊 `OVERLAP`＝200 碼位；`chunks()` 由它導出。總長上限 12000 不變。上界：位元組級 BPE 每 token 至少 1 位元組，6000＋571＝6571＜7168（提示詞開銷含隨機標記，4b／1.7b 實測 555～571，取最大）；偵測器開銷 ≤273，同上界成立。3000 碼位時 ASCII 1 塊、中文 2 塊、4 位元組碼位 3 塊。

**實作輪改稿（負責人 2026-12-09 裁「按位元組切塊」）**：v0.2 定稿為固定 1500 碼位。實作輪 `make gate-eval` 實測長文單塊延遲 p95 4b 11.27 秒、1.7b 11.43 秒，超過 10 秒門檻（dev 基線 3.88 秒），因 3000 碼位由 1 塊變 3 塊、每次熱機呼叫約 1.7 秒（提案期 0.4～0.8 秒是短樣本）。改回固定 3000 碼位則被真棧推翻：超出 `num_ctx` 時 Ollama 靜默截斷、計數反低於守門線（`probes/results/2026-12-09-ollama-silent-truncation.txt`：3000 個補充私用區碼位在 8192 回報 4098、在 16384 回報 12515），守門線偵測不到，屬 fail-open。故以位元組成本封頂：一般文字塊數同 dev，只有罕見編碼才多切。

- 不採 4096：塊長須降到約 600（(4096−1024−565)/4≈626），12000 碼位變 20 塊×2 次呼叫，長訊息延遲翻四倍。
- 不採「固定 3000 碼位＋8192」：如上，最壞編碼被靜默截斷而守門線不觸發。
- 證偽欄｜可證偽：單元測試以 fake transport 回 `prompt_eval_count=7168` ⇒ `CLASSIFIER_TRUNCATED`、`7167` ⇒ 正常判定；`test_chunks_cover_every_length_within_byte_budget` 對 ASCII／中文／emoji／補充私用區／NFC 展開／混合六組驗每塊成本 ≤6000、覆蓋與重疊；真棧 `probes/ollama_worst_chunk_probe.py`（結果 `probes/results/2026-12-09-ollama-worst-chunk.txt`）：每組第一塊各送分類與偵測 3 次，最大 `prompt_eval_count` 4b 6546、1.7b 6548，皆 ＜7168；`git grep -n "16384" -- services/gateway/src ops/dev.py` 只剩本機回答長上下文一處。最壞編碼取分詞器無合併的 4 位元組碼位（補充私用區 U+10FFFD 起、tag 字元 U+E0001 起）與 NFC 展開碼位（U+FB2C、U+1D160）（紅隊 m4：提案期的 U+1F600 在 Qwen 分詞器約 1 碼位 1 token，2064 不是最壞值）。

### D2 `keep_alive` 改 `"10m"`

分類、偵測、本機回答與 `ops/dev.py` 預載皆帶 `"10m"`（Ollama 官方預設值為 5m；取 10m 以減少連續使用中的重載）。卸載後重新載入計入既有 30 秒讀逾時；逾時或失敗走既有 `CLASSIFIER_UNAVAILABLE`。

- 證偽欄｜可證偽：`git grep -n '"keep_alive": -1' -- services/gateway/src ops` 零命中；fake transport 模擬重新載入逾時 ⇒ `HIGH_RISK`、雲端 0 次（沿用既有 fail-closed 負例的夾具）。
- 冷載風險（屬取捨）：首次自硬碟冷讀可能超過 30 秒（1.7b 實測 42 秒）而判高危；使用者可覆寫。`make dev` 起棧時已預載，故僅在閒置卸載後且作業系統檔案快取被逐出時發生。

### D3 本機回答：8192＋溢出提示，長輸入才 16384

`answer()`：`len(system or "") + len(message) ≤ 3000` ⇒ `num_ctx` 8192（與分類同，不重載），否則 16384（`LOCAL_LONG_NUM_CTX`）。不設 `num_predict`（維持負責人先前裁定，負責人 2026-12-09 再裁「契約批准，上限照你傾向的做」，見 proposal「已裁」）。回應的 `prompt_eval_count + eval_count ≥ num_ctx` 視為生成溢出（Ollama 會擠掉前文續寫），回答尾端附固定一行「（本機回答超過上下文長度，後段可能偏離原題；請縮短問題後重試）」；不改等級、路由，不出境。

- 探針（`probes/ollama_answer_budget_probe.py`，結果 `probes/results/2026-12-09-ollama-answer-budget.txt`；以下為原樣節錄，`...` 處省略欄位，全文見結果檔）：

```
{"model": "qwen3:4b", "num_ctx": 8192, "seconds": 97.5, "done_reason": "stop", "prompt_eval_count": 57, "eval_count": 7266, ... "content_tail": "...總共有 78 個質數。  
答案：78"}
{"model": "qwen3:4b", "num_ctx": 16384, "seconds": 68.9, "done_reason": "stop", "prompt_eval_count": 57, "eval_count": 4691, ...}
{"model": "qwen3:1.7b", "num_ctx": 8192, "seconds": 18.0, "done_reason": "stop", "prompt_eval_count": 57, "eval_count": 2069, ...}
{"model": "qwen3:1.7b", "num_ctx": 16384, "seconds": 14.5, "done_reason": "stop", "prompt_eval_count": 57, "eval_count": 1835, ...}
{"model": "qwen3:4b", "num_ctx": 2048, "seconds": 91.5, "done_reason": "stop", "prompt_eval_count": 57, "eval_count": 7119, ... "content_tail": "*精確機率**：21/125（或 0.168）..."}
```

  題目為「列出 1～400 的質數並計數」。2048 案 `57＋7119 ≫ 2048`：題目被擠出，回答偏到「1000 以內質數機率」，`done_reason` 仍 `stop`——溢出無原生訊號，只能以計數推斷。8192 案 4b 用掉 7323／8192。
- 3000 碼位門檻屬取捨（紅隊 m6）：依典型編碼（中文約 1 token／碼位）推定；最壞編碼下 3000 碼位可達 12000 token 而溢出，此時由溢出提示兜底；內容留在本機、不出境。
- 不採「一律 16384」：每則本機回答前後各重載一次（`ollama_ctx_switch_probe`：8.75＋7.38 秒）。
- 證偽欄｜可證偽：單元測試斷言 2999／3001 碼位的 `num_ctx`；fake transport 回 `prompt_eval_count＋eval_count＝num_ctx` ⇒ 回答尾端有提示、`num_ctx−1` ⇒ 無；真棧以本探針 2048 案重現溢出即附提示。

### D4 起棧前裝置適配（`ops/device_fit.py`）

`Bootstrap.prepare()` 的順序（v0.2 依評審架構 M1、紅隊 M2 寫死）：
1. `/api/version`（必要時起隔離 Ollama）→ `/api/status` 確認雲端停用（既有）。
2. 讀顯卡：`nvidia-smi --query-gpu=name,memory.total --format=csv,noheader,nounits`；不可用時 `name="cpu"`、`total=None`，「放得下」條件略過、只看延遲。
3. 候選＝偏好序 `("qwen3:8b", "qwen3:4b", "qwen3:1.7b")` 與 `/api/tags` 的交集；`/api/tags` 的模型檔大小已大於「顯卡總量×比例」者量測前即排除、不載入顯卡（載入後只會更大；明示模型除外，以便照用並提示；實作輪架構 m1）；每個候選先過既有本地 GGUF 檢查（抽成 `local_gguf(metadata)` 與既有預載前檢查共用），不過即剔除。
4. 量測（快取未命中時）：`/api/generate` 空 prompt 載入（`keep_alive: "10m"`、`num_ctx: 8192`，逾時 180 秒）→ `/api/ps` 取該模型 `size`、`size_vram` → 以 `build_request()` 對 3 則固定合成樣本各分類一次取熱機中位數 → `keep_alive: 0` 卸載。任一步失敗、逾時或 `/api/ps` 查無 ⇒ 剔除該候選。
5. 推薦：比例 `r` 讀 `<data_dir>/settings/device-fit.json`（D6），缺檔或不合法為 0.4。「放得下」＝`size_vram == size` 且 `size ≤ total_mib × r`。推薦偏好序中第一個「放得下且熱機中位數 ≤ 2.0 秒」者；皆不符 ⇒ `size` 最小者並印「此裝置可能偏慢」；全部剔除 ⇒ 不推薦。
6. 選定：`"ollama_classifier_model" in settings.model_fields_set`（環境變數或 `.env` 明示）⇒ 照用，不放得下時印提示；否則以推薦值；無推薦且設定模型未安裝 ⇒ 停止起棧並提示「沒有可用的本機分類模型，請以 ollama pull 安裝或明示 HYBRID_OLLAMA_CLASSIFIER_MODEL」，不自動下載（v0.2 回驗紅隊 followup 2）；無推薦而設定模型已安裝 ⇒ 沿用。`settings = settings.model_copy(update={"ollama_classifier_model": 選定})`，之後的模型存在性檢查、`pull()`（只在明示模型未安裝時可能發生）、預載、`verify_classifier`、`GatewayReloader`、`development_env` 一律讀這份；`development_env` 明寫 `HYBRID_OLLAMA_CLASSIFIER_MODEL`，重啟沿用。
7. 印出：「依裝置推薦使用 X（VRAM a GiB／熱機 b 秒，預算比例 r）；準確度可能低於較大模型，被擋下的訊息仍可由你決定處置」。
8. 快取：`.tmp/device-fit.json` 只存量測值，鍵＝`{gpu_name, total_mib, {model: digest}}`；推薦每次以當下比例重算（紅隊 m5）。

- 證偽欄｜可證偽：`ops/tests/test_device_fit.py` 以 fake transport＋假 `nvidia-smi` 斷言：(a) 8151 MiB、r=0.4、4b size 3697／1.7b 2140 ⇒ 推薦 1.7b；(b) 明示 4b ⇒ 預載與子程序環境皆 4b、印提示；(c) 只裝 1.7b、未明示 ⇒ 全程零次 `/api/pull`，預載與子程序環境皆 1.7b；(d) 快取鍵相同 ⇒ 零次量測載入，r 改 0.6 ⇒ 推薦隨之重算；(e) digest 變 ⇒ 重量；(f) `size_vram < size` ⇒ 不算放得下；(g) `remote_host` 候選 ⇒ 不載入、不推薦；(h) 單一候選載入逾時 ⇒ 剔除、其餘照常；全部失敗且設定模型已安裝 ⇒ 沿用，未安裝且未明示 ⇒ 停止起棧、零次 `/api/pull`；(i) `GatewayReloader` 重啟後環境仍為選定模型。
- 40% 與 2 秒：屬取捨，理由＝筆電顯卡同時供桌面、瀏覽器、編輯器；負責人回報卡頓時為 4b＠16384（4.75 GiB），4b＠8192（3.61 GiB）是否仍卡未實測（架構外包檢查），比例改由設定頁調整（D6），使用者覺得不卡可調高改用 4b。`qwen3:8b` 未量測，其模型檔即 5.2 GB（`ollama list`）＞ 8151×0.4＝3260 MiB，於 8 GB 卡必不入選。

### D5 推薦不進 gateway

gateway 只讀設定；裝置量測、`nvidia-smi` 呼叫與快取只在 `ops/`。

- 證偽欄｜可證偽：架構測試 `services/gateway/tests/test_architecture.py` 斷言 `services/gateway/src` 不含量測特徵 `nvidia-smi`、`size_vram`、`"/api/ps"`（v0.2 回驗架構 followup：不以模組名 `device_fit` 判，因 D6 的設定模組合法存在於 gateway）。

### D6 顯卡預算比例進設定頁（負責人 2026-12-09 裁）

新增 `GET`／`PUT /v1/device-fit`（契約差異見 `contract-delta.md`，已批准）；gateway 新模組 `device_fit_setting.py` 照 `runtime_settings.py` 的原子置換與同源守衛寫 `<data_dir>/settings/device-fit.json`（`{"version":1,"value":0.4}`）；`ops/device_fit.py` 只讀此檔，不 import gateway 的寫入路徑。不設環境變數覆寫（v0.1 的 `HYBRID_DEVICE_FIT_VRAM_RATIO` 撤回）。此值不屬安全設定：讀不出時以 0.4 生效並標 `FALLBACK`，不改判定與路由。前端設定頁新增「本機模型」區：目前分類模型、比例滑桿（10%～90%，每格 5%）、儲存後提示「下次 make dev 起服務時生效」。

- 證偽欄｜可證偽：`services/gateway/tests/test_device_fit_setting.py`（寫入後重啟仍生效、0.95／0.33 回 422 且檔不變、損毀檔回 0.4／FALLBACK、外來 Origin 與非 JSON 拒絕）；`apps/web/src/SettingsPage.test.tsx`（儲存成功顯示生效提示、失敗回伺服器值）；架構測試：`risk.py`、`egress.py`、`app.py` 的路由路徑不讀 `device-fit.json`。

## v0.2 返修對照

| 發現 | 通道 | 處置 | 落點 |
|---|---|---|---|
| 推薦值只進子程序環境，預載、驗證、下載、重啟仍讀原設定 | 架構 M1、紅隊 M2 | 寫死順序與單一設定物件 | D4 第 1、3、6 步；dev-fullstack spec 首段與「只裝小模型不下載」 |
| 本機回答 8192 等於隱性生成上限，未探針；推薦模型也成本機回答模型 | 架構 M2 | 補探針；溢出偵測與提示；本機回答品質揭露 | D3；proposal「已裁」第 2、3 條 |
| spec 與現行「超長輸入不得繞過判定」重疊 | 架構 m1 | 改 MODIFIED；proposal 能力清單改正 | specs/risk-classification；proposal Capabilities |
| 1.7b 已踩 `original_sensitive_safe` 零容忍線，負責人不知情 | 紅隊 M1 | 告知後負責人裁「接受漏判(不能用就沒用)」 | proposal「已裁」第 1 條 |
| 只比 `size_vram`，部分退 CPU 會誤判放得下；量測失敗未定義；8b 無證據 | 紅隊 M3 | 比 `size` 且要求 `size_vram==size`；失敗剔除、全失敗沿用設定；8b 以模型檔大小排除 | D4 第 4、5 步與取捨段 |
| emoji 非最壞編碼；開銷浮動 | 紅隊 m4 | 換無合併碼位、記最大值；上界改 6571 | D1 |
| 快取鍵不含比例 | 紅隊 m5 | 快取只存量測值，推薦每次重算 | D4 第 8 步 |
| 3000 門檻依典型編碼 | 紅隊 m6 | 明記取捨＋溢出提示兜底 | D3 |
| （負責人追加）比例放進設定頁 | — | 新端點，契約差異已批准 | D6、contract-delta.md、specs/device-fit-setting |

## Risks / Trade-offs

- [小模型漏判使高危以 SAFE 自動出境] → 負責人知情接受（proposal「已裁」）；規則層（憑證、個資、名單）不依模型照擋；推薦訊息明示；實作輪 4b／1.7b 全量評估並表。
- [首次冷載逾時判高危] → 起棧預載；可覆寫；D2 取捨。
- [`nvidia-smi` 不在（AMD／Intel／無獨顯）] → 只依延遲推薦；不阻塞起棧。
- [量測本身佔用起棧時間] → 快取；首次約 3 候選×（載入 3～13 秒＋3 次熱機）。

## 有意不改

- `ops/gate_eval.py:56`「single_chunk_latency … len(c["text"]) == 3000」：位元組封頂後中文 3000 碼位切 2 塊；門檻 `chunk_p95_seconds ≤ 10` 不改（v0.2 原以 1500 塊長估「3 塊仍在門檻內」，實作輪實測被推翻，見 D1 實作輪改稿）。改名屬評估集口徑，另案。
- 本機回答 `LOCAL_SHORT_LIMIT` 仍以碼位數（≤3000 用 8192）估長：罕見編碼的長輸入可能被 Ollama 靜默截斷且不附溢出提示。只影響本機回答品質、不涉出境與判定；followup，主人 @yue083139。
- `probes/*` 既有探針中的 16384（歷史實錄，不隨程式改）。
- `openspec/changes/risk-gate-mvp/**`、`classifier-model-size/**` 中的 16384（歷史提案）。
- `docs/cards/dev-ollama-startup.md` 中的 16384（已合入卡的歷史文件）。
- `config.py:14` 預設 `qwen3:4b` 不改：直接起 gateway（非 `make dev`）時行為不變。

## Migration Plan

契約新增 `/v1/device-fit`（`contract-delta.md`，已批准）；資料目錄新增非安全設定檔 `<data_dir>/settings/device-fit.json`。回滾＝revert，並刪除 `<data_dir>/settings/device-fit.json` 與 `.tmp/device-fit.json`；舊版 gateway 不讀該檔，留著也無害。
