# 本機分類模型貼合裝置：降上下文、閒置卸載、起棧前推薦模型 v0.1

版本：v0.1
檔位：S（風險分級口徑：分類上下文 `num_ctx`、塊長、分類模型選擇；本機回答路徑）；主人：@yue083139；狀態：提案稿，待提案輪雙通道評審。
評審閉環否：提案輪未派。測試與門禁綠否：提案前探針三支已跑（原樣輸出見 design「探針實錄」）；`make gate-docs` 待本批提交前跑。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-170～M-176，皆 uncovered，守門皆「計畫新增」；不改既有行。

1. 選「分類與注入偵測 `num_ctx` 16384→8192、塊長 3000→1500（步距 1300、重疊 200），截斷守門改由同一常數推導 `NUM_CTX − 1024`」／代價：長訊息塊數約翻倍（12000 碼位由 5 塊變 10 塊），塊數變多但單次變快／可被「1500 個 4 位元組碼位的最壞輸入使 `prompt_eval_count ≥ 7168` 而未判 `CLASSIFIER_TRUNCATED`」或「gateway 與 ops 任一處仍寫死 16384 作分類上下文」證偽。
2. 選「分類模型 `keep_alive` 由 `-1`（常駐）改 `"10m"`；閒置卸載後下一則重新載入，載入失敗或逾時沿用既有 fail-closed（`HIGH_RISK`）」／代價：閒置後第一則慢 3～6 秒（實測冷載）；首次自硬碟冷讀可能逾 30 秒而判高危，使用者可覆寫／可被「卸載後重新載入失敗時任一路徑出境」或「預載或分類請求仍帶 `keep_alive: -1`」證偽。
3. 選「本機回答與分類共用 8192；系統指示＋訊息合計超過 3000 碼位才改用 16384（Ollama 以替換方式重載，不並存）」，不採「本機回答一律 16384」（實測每次切換重載 7～9 秒）／代價：長本機回答多一次重載、隨後第一則分類再重載一次／可被「≤3000 碼位的本機回答請求帶 16384」或「切換後 `/api/ps` 出現兩份同模型」證偽。
4. 選「`make dev` 起棧前做裝置適配：對本機已安裝的候選模型（`qwen3:8b`／`qwen3:4b`／`qwen3:1.7b`）各以 8192 載入並跑 3 則合成樣本，量常駐 VRAM 與熱機延遲；推薦『VRAM ≤ 顯卡總量 40% 且熱機 ≤ 2 秒』中偏好序最前者；未明示 `HYBRID_OLLAMA_CLASSIFIER_MODEL` 時以推薦模型起棧，明示時照用並在超出預算時提示；結果依顯卡與模型 digest 快取，不自動下載模型」／代價：首次起棧多約 30 秒量測；推薦較小模型時判定準確度可能下降（負責人 2026-12-09 裁：不需完全準確）／可被「明示模型被改用推薦值」「未安裝的候選被下載」「快取鍵相同卻重測、或顯卡變更卻沿用」證偽。
5. 選「推薦只影響本機開發起棧（`ops/`），gateway 仍只讀 `HYBRID_OLLAMA_CLASSIFIER_MODEL`；分類口徑的 fail-closed 與規則層不變」／代價：直接 `uvicorn` 起 gateway 時不會有推薦／可被「`services/gateway/src` 出現裝置量測或模型推薦邏輯」證偽。

## 負責人 2026-12-09 原話

- 「先降上下文 跟卸載」
- 「做程序減負 在make dev開棧使用之前簡單測試適合的模型並推薦給使用者 現在可以讓使用者決定出不出境後不需要完全準確 去貼合使用者裝置的短版去開服務 不然用都沒法用」
- 「好 照這個做 評審完直接實作」
- 批准範圍＝本卡提案定稿版。本卡不改 `contracts/`；若評審導致契約變更，先報再做。

## 未決呈裁

1. **小模型的漏判代價**：使用者能決定出境的只有被擋下（`HIGH_RISK`）的訊息；判成 `SAFE` 的會自動出境、使用者看不到。換小模型的真正風險是高危漏判。實測（部分，114/180 條，`qwen3:1.7b` 對 `qwen3:4b` 基線）：1.7b 多判對 4 條、多判錯 1 條（ZH28 高危判 SAFE）。我傾向照負責人裁定推薦較小模型，並在推薦訊息明示「準確度可能較低」；完整評估於實作輪以 1.7b 全量重跑並貼表。不阻塞。
2. **VRAM 預算 40%**：取捨值，理由＝筆電顯卡同時供桌面、瀏覽器、編輯器使用；本機 8 GB 卡下 4b（3.61 GiB）超出、1.7b（2.09 GiB）入選。我傾向 40%，可由 `HYBRID_DEVICE_FIT_VRAM_RATIO` 覆寫。不阻塞。

## Why

負責人回報開服務後電腦明顯卡頓。實測：`qwen3:4b` 以 `num_ctx=16384` 常駐（`keep_alive: -1`）佔 4.75 GiB VRAM，8 GB 筆電顯卡（RTX 5070 Laptop）當時已用 6.5 GB，與桌面合成、瀏覽器、Wallpaper Engine 爭用；系統 RAM 尚餘約 12.9 GB、閒置 CPU 不到半核，瓶頸在 VRAM。override-three-choices 合入後，被擋下的訊息使用者可自行選擇處置，分類準確度不必以最大模型保證。

## What Changes

- `services/gateway`：分類／偵測／本機回答的 `num_ctx` 由單一常數推導（分類 8192；本機回答依長度 8192 或 16384）；截斷守門由常數推導；`keep_alive` 改 `"10m"`；塊長 1500、步距 1300。
- `ops/dev.py`：獨立 Ollama 以 `OLLAMA_CONTEXT_LENGTH=8192` 起；預載改 `keep_alive: "10m"`、`num_ctx: 8192`；新增裝置適配步驟（`ops/device_fit.py`），量測、推薦、快取於 `.tmp/device-fit.json`。
- 文件：`docs/workflow.md:63` 探針說明、`README.md` 起棧段補裝置適配說明。
- 探針：`probes/ollama_footprint_probe.py`、`probes/ollama_ctx_switch_probe.py` 與結果檔。

## Capabilities

### New Capabilities

無。

### Modified Capabilities

- `risk-classification`：新增「分類上下文與塊長的可證上界」「分類模型閒置卸載」兩項要求。
- `dev-fullstack`：新增「起棧前裝置適配與模型推薦」要求。

## Impact

- 程式：`services/gateway/src/hybrid_gateway/{ollama_client.py,risk.py}`、`ops/dev.py`、新檔 `ops/device_fit.py`；測試 `services/gateway/tests/`、`ops/tests/test_dev.py`、新檔 `ops/tests/test_device_fit.py`。
- 契約：不改（訊息上限 11000、判定輸入上限 12000 不變）。
- 評估集：`ops/gate_eval.py:56` 的「單塊延遲」案例仍為 3000 碼位，現切為 3 塊；門檻不改（有意不改，見 design）。
