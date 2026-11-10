## 1. 提案

- [x] 1.1 凍結候選探針與開發集實錄入庫（`probes/classifier_grounded_probe.py` 凍結於 45ad499；`probes/results/2026-11-10-*-dev.jsonl` 各檔末行 summary 可重讀）。
- [x] 1.2 以 grounded5 原始資料離線重算 D2 證據規則（指令：讀 `probes/results/2026-11-10-grounded5-dedup-dev.jsonl`，對每列 raw 套 `evidence_flagged`），讀數入 design D2。
- [x] 1.3 負責人允許後重跑完整預覽（2026-11-10 跑完 180/180：FAIL，`original_sensitive_safe` 4＝ZH05／08／12／14；本卡依規停在提案）：隔離 Ollama `127.0.0.1:11435`、`OLLAMA_NO_CLOUD=1`，執行 `HYBRID_OLLAMA_BASE_URL=http://127.0.0.1:11435 uv run --project services/gateway python probes/candidate_eval_preview.py --results probes/results/<日期>-candidate-eval-preview.jsonl`，180/180 原樣摘要入 proposal；FAIL 即停在本卡。
- [ ] 1.4 提案紅隊＋架構各一通道（`Skill(review-dispatch)` 派單），藥方由原通道回驗。
- [x] 1.5 負責人批准 `risk-classification` 規格改寫（proposal「未決呈裁」第 1 條），裁定原文入 proposal（2026-11-10「繼續 批准」）。

## 2. 先紅驗收

- [ ] 2.1 `services/gateway/tests/test_classifier_grounded.py`：照抄 delta spec 每個 Scenario（作廢、標籤非緊鄰、自稱虛構、宣稱無證據、證據未落地、present 型別不符、重複鍵）；實作前跑出 failed 計數並保存原樣輸出。
- [ ] 2.2 零出境負例：第二遍逾時、第二遍輸出無法解析、第二遍例外，三案斷言雲端轉接器呼叫 0 次；實作前紅。
- [ ] 2.3 提示全文守門：單測逐字比對 `GROUNDED_V5_SYSTEM`、`LABELS`、`ROLES` 與探針凍結版相同。

## 3. 實作

- [ ] 3.1 `classifier_prompt.py`：新 schema、提示、`parse_output` 回傳逐類證據、`residue` 與證據判定；`ollama_client.warmup` 改以新 schema 判就緒；2.x 全綠。
- [ ] 3.2 `risk.py`：去重送審與重複句第二遍，兩遍逐塊照現行分類＋注入偵測流程；原因碼對應 design D2；2.x 全綠。
- [ ] 3.3 `make gate-pr` 退出 0，保存 gateway／ops／web 的 passed 計數。
- [ ] 3.4 隔離 Ollama 下完整 `make gate-eval`：退出 0 且 `gate-eval: PASS`，逐項報 11 個門檻；FAIL 即停，保存實錄呈裁，不調參。

## 4. 評審與交付

- [ ] 4.1 實作紅隊＋架構各一通道（只掃 diff），原通道回驗；更新 M-053、M-055、M-086、M-087 的真實狀態。
- [ ] 4.2 本卡 PR：首屏寫檔位、評審閉環、門禁、merge 三問、design→實作對照表；由負責人推送並終審。
- [ ] 4.3 合併態全量 `make gate` 綠後報「都綠否」；關閉 #14／#15／#16 或在卡上註明改追本卡。
