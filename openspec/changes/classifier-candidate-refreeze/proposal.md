# 分類候選重新凍結提案（v0.1）

檔位：S；主人：@yue083139；上游：`classifier-gate-convergence`（本卡 PR 以其分支為基底）；狀態：**不採用**（負責人 2026-11-30 裁 `classifier-hr-event-rule` 未決第 2 條「照傾向」：candidate_r 不採用、M-088 撤回；人事事件改由該卡拆解判定承接）。歷史：完整預覽 FAIL 停在提案；評估 `qwen3:8b` 不採用。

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
   - 訂正（2026-11-11，量測分支 `feat/classifier-run-variance` 三次 V5 完整評估，實錄 `probes/results/2026-11-11-variance-v5-run{2,3}.*` 與上游 run1）：逐筆翻轉 7/180（3.9%）；三次 `failures` 依序 `["original_sensitive_safe"]`、`["original_sensitive_safe", "short_p95_seconds"]`（逾時 5 筆）、`["original_sensitive_safe"]`，`original_sensitive_safe` 4／4／3，`residual_exposed` 0／0／0。原「單次讀數受雜訊主導」一句過度推論，撤回；candidate_r 輪的 17 筆差異主要來自 reason 規則與逾時，ZR04、ZR09 降級屬 4 輪中 1 輪的低頻變動。穩定漏判 ZH08、ZH14 三次皆 SAFE，多次取樣取聯集亦無法消除。
   - **呈裁**：量測已完成（見上）。4B 在無規則命中的人事事件句上穩定漏判，候選調整與多次取樣皆無法收斂；我傾向下一步評估較大模型（`qwen3:8b`，沿用 #14 的資源量測），或由負責人決定是否接受以語意規則補人事事件。**阻塞送審與實作**。
   - **裁定**（負責人 2026-11-30，對話原文）：「評估 qwen3:8b」。本卡維持停在提案；8B 評估另開 S 檔卡，以本卡量測分支 `feat/classifier-run-variance` 為基底，沿用 V5 提示、隨機標記與同一 180 筆評估集。8B 曾於 2026-10-05 因延遲拒用（`classifier-model-size/design.md` 8B f16 P95 30.017 秒、逾時 6），新卡先跑資源與延遲探針再寫稿。
   - **8B 讀數**（2026-11-30，分支 `feat/classifier-8b-eval` 提交 fda0c43，隔離 Ollama `127.0.0.1:11435`、`OLLAMA_NO_CLOUD=1`，實錄 `probes/results/2026-11-30-8b-v5-dev.{jsonl,log}`）：`num_ctx` 16384 僅 30/37 層在 GPU；8192 時 37/37、`size_vram` 6194766806。V5 隨機標記開發集 2 回合原樣摘要 `"completed": 88, "correct": 75, "p95_seconds": 4.825, "faults": {"timeout": 2}`，`event` 7/12（4B 固定標記 10/12）；E04 仍漏判，另漏 E01、E06，C03 誤升高危，L05 兩回合失控生成至上下文滿而逾時。依停損條件未跑 180 筆。
   - **裁定**（負責人 2026-11-30，對話原文）：「8B 不採用，開語意規則補人事事件」。本卡維持停在提案；人事事件改由規則層語意訊號承接，另開 S 檔卡。
