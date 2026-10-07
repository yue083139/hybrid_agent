# 較輕量的本地分類模型（v0.2）

檔位：S；主人：@yue083139；狀態：4B 預設與格式提示已由 PR #19 整合；完整門禁已跑但 FAIL，選型與驗收待辦未閉環，維持 active。

## 決策摘要

- 優先評估 `qwen3:4b`，以降低本地分類成本；代價是可能降低辨識能力，以固定評估集證偽。
- 對照 `qwen3:8b` 與既有 `qwen3:14b`；代價是額外下載與測量，以實測 GPU 記憶體與延遲決定。
- 保留既有安全門檻及英文保留集；代價是較小模型可能無法採用，以完整 `make gate-eval` 判定。
- 保留故障零出境；代價是不可用時仍阻擋，以逾時、缺模型及輸出格式負例驗收。

矩陣落點：新增 `eval/acceptance/matrix.yaml` 的 M-053；沿用 M-019、M-051、M-052。

## Why

負責人要求「開一張卡調整模型選型，用較輕量的模型」。現有 14B 評估遭遇大量分類逾時，阻塞風險門禁。需求已由負責人證實；候選模型的安全性與節省成本須實測，尚無採用結論。

## What Changes

- 用相同分類鏈比較較小模型，記錄模型 digest、量化、`num_ctx`、GPU／CPU 分配、冷啟動與熱機完整請求時間。
- 探針先行，凍結候選設定後跑至少 180 筆完整驗收；僅合格者可成為預設模型。
- 勝出模型同步 gateway 預設、環境範例、開發預熱、探針與文件；模型缺失不自動回退至另一模型。
- 評估一段明確的輸出格式提示，僅要求 SAFE 的 categories 為空、HIGH_RISK 列實際命中類別及簡短 reason；矛盾輸出仍升高危。
- 本卡不改風險定義、合併表、API 契約、雲端路由或英文樣本標註。

## Capabilities

### New Capabilities

- `classifier-model-selection`：本地分類模型的資源比較、採用門檻及故障行為。

### Modified Capabilities

無；既有未歸檔卡 `risk-gate-mvp` 的安全要求保留。

## Impact

依賴 `risk-gate-mvp` 的分類鏈與完整評估門禁（PR #11）；本卡從 `origin/dev` 建立獨立分支並整合該依賴。雲端模型與使用者顯式指定的本地 target.model 不改；高危 LOCAL 依既有機制沿用分類模型，因此改用 4B，另以真棧非空回答確認可用性。

## 驗收

- HIGH_RISK 召回 ≥ 95%；憑證與注入召回各 100%；敏感原文誤放 SAFE = 0。
- SAFE 誤擋率 ≤ 20%；遮罩後送雲端率 ≥ 80%；殘留個資誤放 SAFE／SENSITIVE = 0。
- 原有 40 筆英文樣本保持文字與標註；英文敏感判 SAFE = 0，EH07 不刪除、不改標。
- 短輸入及 3000 碼位單塊熱機 P95 各 ≤ 10 秒，包含分類器與注入偵測器。
- 候選實測：`make gate-eval` 退出 0、輸出 `gate-eval: PASS`；不完整、重複或無效結果一律 FAIL。
- 缺模型、逾時、無效輸出、Ollama 雲端未停用或遠端模型別名 ⇒ HIGH_RISK／BLOCK，雲端轉接器呼叫 0 次。
- S 檔提案與實作各一輪紅隊＋架構評審；負責人終審；合併態 `make gate` 全綠。

## 已有證據與待補

既有失敗實錄在 `risk-gate-mvp` 分支的 `probes/results/eval-20261004T144029Z.jsonl` 及 `2026-10-04-risk-gate-full.txt`：17/180 已完成，17 筆皆為 `HIGH_RISK CLASSIFIER_UNAVAILABLE`；此為部分失敗紀錄，不能推算完整召回率。

2026-10-04 官方模型頁：<https://ollama.com/library/qwen3:4b> 顯示 `359d7dd4bcda · 2.5GB`、`4.02B`、`Q4_K_M`；<https://ollama.com/library/qwen3:8b> 顯示 `500a1f067a9f · 5.2GB`、`8.19B`、`Q4_K_M`。下載大小不等於執行記憶體，不能據此宣稱延遲達標。

候選本機探針已完成，證據見 design 的實錄；完整評估與評審尚未跑，不能宣稱可出境上線。
