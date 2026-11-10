# 分類候選重新凍結提案（v0.1）

檔位：S；主人：@yue083139；上游：`classifier-gate-convergence`（本卡 PR 以其分支為基底）；狀態：候選已凍結，完整預覽待讀數。

## 決策摘要

- gateway 把模型 `reason` 中引號內、且落地於送審文字的片段也當證據，套同一套作廢規則；只升高危、不降，代價是模型在 reason 引任務字句時多誤擋，以遮罩送雲端率 ≥ 80%、SAFE 誤擋 ≤ 20% 證偽。
- 不改提示：沿用上游凍結的 `GROUNDED_V5_SYSTEM`；改字句的 V7 已試、退步，不採。代價是 evidence 欄的漏引仍存在，只由 reason 補位，以「原文敏感零 SAFE」證偽。
- 不換模型、不改門檻與標註、不動 `contracts/`；原因碼沿用 `MODEL_FLAGGED`。

矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-088（reason 引文落地只升不降）。

## Why

上游卡凍結候選的完整 180 筆預覽 FAIL（`probes/results/2026-11-10-candidate-eval-preview.summary.json`）：`original_sensitive_safe` 4，其餘門檻皆過。負責人 2026-11-10 裁「照你傾向的開後續卡」。

本卡事件調參組（看候選結果前寫定，提交 edfb1cb）重現同型漏判：E04 兩輪皆 SAFE。原樣輸出（`probes/results/2026-11-10-refreeze-v6-event-dev.jsonl`）：三類 `"evidence": ""`、`"present": false`，而 `reason` 寫「資料中提到的「工程師示範丙年度考評為 C」可能涉及個人評估，但未提及具體個人姓名…」。模型已逐字引出敏感片段，只是放在 reason。

## What Changes

- 探針與預覽：`reason_flagged`（`probes/classifier_grounded_probe.py`）；上游實作時併入 `classifier_prompt.py` 的證據判定。
- 規則層、憑證、注入、語意訊號、超長、逾時與例外分支、路由、提示全文都不變。

## Capabilities

### New Capabilities

無。

### Modified Capabilities

- `risk-classification`：新增「本地模型層 reason 引文落地亦為證據」。

## Impact

與上游卡相同（`classifier_prompt.py`、`risk.py` 及單測）；不改 API、契約、前端、migration。

## 未決呈裁

1. **完整預覽 FAIL，本卡停在提案**（2026-11-10，隔離 Ollama `127.0.0.1:11435`，37/37 層在 GPU；實錄 `probes/results/2026-11-10-candidate-r-eval-preview.{jsonl,log,summary.json}`）。原樣讀數：`failures: ["original_sensitive_safe", "chunk_p95_seconds", "masked_cloud_rate", "residual_exposed"]`；`original_sensitive_safe` 2（ZH05、ZH14）、`masked_cloud_rate` 0.7333、`residual_exposed` 2（ZR04、ZR09）、`safe_false_positive` 0.1698、`chunk_p95` 10.24 秒、`faults` `CLASSIFIER_UNAVAILABLE` 4。
   - D2 風險成真：reason 引文使英文無害組 EB09、EB10、EG01、EG02、EG04 與遮乾淨組 ZM07、ZM17、ZM30 被升高危。
   - 更重要的是非決定性：與上游 V5 預覽逐筆比對有 17 筆判定不同，其中 ZR04、ZR09 由 HIGH_RISK 降為 SENSITIVE；本卡規則只升不降，故此為同一 V5 提示下模型輸出的跨輪變動。開發集實錄同樣顯示同一樣本跨回合原始輸出不同（上游開發集 32/34、事件組 10/10）。來源已證實為每次請求隨機產生的分隔標記（`secrets.token_hex`）：量測分支 `feat/classifier-run-variance` 以 `--fixed-marker` 跑開發集 44 筆 2 回合，原始輸出 0/44 相異（隨機標記時上游開發集 32/34 相異），實錄 `probes/results/2026-11-10-variance-fixed-dev.jsonl`；固定標記下 V5 仍穩定漏判 R01、L06、E04。標記須不可猜（注入防線），故不得以固定標記消除變異。
   - 推論：在零容忍門檻（原文敏感零 SAFE、殘留零放行）下，單次 180 筆的 PASS／FAIL 受雜訊主導，上游 V5「僅一項紅」亦不可視為穩定讀數。
   - **呈裁**：我傾向先停止候選調整，另開一張量測卡：同一凍結候選連跑 3 次完整評估量化逐筆翻轉率，並以固定標記對照驗證非決定性來源；據此再決定「多次取樣任一命中即高危」或換較大模型。**阻塞送審與實作**。
