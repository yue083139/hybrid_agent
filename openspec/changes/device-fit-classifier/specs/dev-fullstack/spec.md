## ADDED Requirements

### Requirement: 起棧順序與單一分類模型設定

`make dev` MUST 依序：確認 Ollama 已停用雲端 → 裝置適配 → 以選定模型取代設定中的分類模型（單一設定物件）→ 以選定模型執行既有的模型存在性、本地 GGUF 檢查、預載與分類器驗證 → 起 gateway；gateway 每次重啟 MUST 沿用同一選定模型。未明示 `HYBRID_OLLAMA_CLASSIFIER_MODEL` 時 MUST 採推薦模型並印出所用模型、VRAM、熱機延遲與「準確度可能低於較大模型」；明示時 MUST 照用，不放得下時 MUST 印出提示；無推薦時：設定模型已安裝 MUST 沿用；未安裝且未明示 MUST 停止起棧並提示，MUST NOT 自動下載。

#### Scenario: 未明示模型時以推薦模型起棧
- **WHEN** 未設定 `HYBRID_OLLAMA_CLASSIFIER_MODEL`，顯卡 8151 MiB、比例 0.4，量得 `qwen3:4b` size 3697 MiB、`qwen3:1.7b` size 2140 MiB，皆完全在顯卡上、熱機 ≤ 2 秒
- **THEN** 推薦 MUST 為 `qwen3:1.7b`；預載、分類器驗證與 gateway（含重啟後）MUST 皆使用 `qwen3:1.7b`

#### Scenario: 明示模型不被覆寫
- **WHEN** 已設定 `HYBRID_OLLAMA_CLASSIFIER_MODEL=qwen3:4b`，推薦為 `qwen3:1.7b`
- **THEN** 預載與 gateway MUST 使用 `qwen3:4b`，且 MUST 印出超出預算的提示

#### Scenario: 只裝小模型不下載
- **WHEN** 本機只安裝 `qwen3:1.7b`，未明示模型
- **THEN** 起棧全程 MUST NOT 呼叫 `/api/pull`，gateway MUST 使用 `qwen3:1.7b`

### Requirement: 候選模型量測與推薦

裝置適配 MUST 只量測本機已安裝且通過本地 GGUF 檢查的候選（偏好序 `qwen3:8b`、`qwen3:4b`、`qwen3:1.7b`），MUST NOT 呼叫 `/api/pull`，量測文字 MUST 只用合成樣本。每個候選以 `num_ctx` 8192 載入後取 `/api/ps` 的 `size`、`size_vram` 與 3 則樣本的熱機延遲中位數，量完即卸載；載入失敗、逾時或查無 ⇒ MUST 剔除。「放得下」＝`size_vram` 等於 `size` 且 `size` 不超過顯卡總量 × 預算比例；推薦 MUST 為放得下且熱機 ≤ 2 秒者中偏好序最前者，無則為 `size` 最小者並提示可能偏慢；全部剔除 ⇒ 無推薦。

#### Scenario: 部分退到 CPU 不算放得下
- **WHEN** 某候選 `size_vram` 小於 `size`
- **THEN** 該候選 MUST NOT 被視為放得下

#### Scenario: 遠端別名候選被剔除
- **WHEN** 某候選 `/api/show` 帶 `remote_host`
- **THEN** 該候選 MUST NOT 被載入量測、MUST NOT 被推薦

### Requirement: 預算比例與量測快取

預算比例 MUST 讀自資料目錄 `settings/device-fit.json`，檔不存在、讀不出或不合法時 MUST 為 0.4。量測值 MUST 依「顯卡名稱、顯卡總量、候選 digest」快取於 `.tmp/device-fit.json`，鍵相同時 MUST NOT 重測；推薦 MUST 每次以當下比例自量測值重算。

#### Scenario: 快取命中與比例變更
- **WHEN** 快取鍵與本次相同，但設定頁把比例由 0.4 改為 0.6
- **THEN** MUST NOT 載入任何候選量測，推薦 MUST 以 0.6 自快取量測值重算
