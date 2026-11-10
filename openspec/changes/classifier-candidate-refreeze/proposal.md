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

1. **完整預覽讀數**：見 tasks 1.5；FAIL 即停在本卡、不調參。**阻塞送審**。
