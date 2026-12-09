## ADDED Requirements

### Requirement: 起棧前裝置適配與模型推薦

`make dev` 在預載分類模型前 MUST 對本機已安裝的候選模型（偏好序 `qwen3:8b`、`qwen3:4b`、`qwen3:1.7b`）量測以 `num_ctx` 8192 載入後的常駐 VRAM 與熱機分類延遲，並推薦「VRAM 不超過顯卡總量 × 比例（預設 0.4，可由 `HYBRID_DEVICE_FIT_VRAM_RATIO` 覆寫）且熱機延遲不超過 2 秒」者中偏好序最前的模型；無候選符合時 MUST 推薦已安裝中 VRAM 最小者並提示。量測 MUST NOT 下載未安裝的模型，量測文字 MUST 只用合成樣本。未明示 `HYBRID_OLLAMA_CLASSIFIER_MODEL` 時 MUST 以推薦模型起棧並印出所用模型；明示時 MUST 照用，超出預算時 MUST 印出提示。量測結果 MUST 依「顯卡名稱、顯卡總量、候選模型 digest」快取於 `.tmp/device-fit.json`，鍵相同時 MUST NOT 重測。

#### Scenario: 未明示模型時以推薦模型起棧
- **WHEN** 未設定 `HYBRID_OLLAMA_CLASSIFIER_MODEL`，顯卡 8 GB，量得 `qwen3:4b` 3.61 GiB、`qwen3:1.7b` 2.09 GiB，兩者熱機皆在 2 秒內
- **THEN** 推薦 MUST 為 `qwen3:1.7b`，gateway MUST 以 `qwen3:1.7b` 為分類模型啟動

#### Scenario: 明示模型不被覆寫
- **WHEN** 已設定 `HYBRID_OLLAMA_CLASSIFIER_MODEL=qwen3:4b`，推薦為 `qwen3:1.7b`
- **THEN** gateway MUST 以 `qwen3:4b` 啟動，且 MUST 印出超出預算的提示

#### Scenario: 不下載候選
- **WHEN** 本機只安裝 `qwen3:1.7b`
- **THEN** 量測 MUST 只涵蓋 `qwen3:1.7b`，MUST NOT 呼叫 `/api/pull`

#### Scenario: 快取命中
- **WHEN** 快取檔的顯卡名稱、總量與候選 digest 皆與本次相同
- **THEN** MUST NOT 載入任何候選量測，直接採用快取的推薦
