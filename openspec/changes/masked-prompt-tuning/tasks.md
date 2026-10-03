# masked-prompt-tuning — tasks（v0.1）

## 0. 實作前

- [ ] 0.1 補核 design「業界對標」三項官方文件並附連結與存取日期

## 1. 驗收先行

- [ ] 1.1 `eval/acceptance/matrix.yaml` 新增 M-018（等級類別矛盾 ⇒ HIGH_RISK，守門 `tests/test_classifier_prompt.py`）、M-019（遮罩後送雲端率 ≥ 80%，守門 `make gate-eval`，狀態 `uncovered` 至 `risk-gate-mvp` 落地 `gate-eval`）
- [ ] 1.2 先寫失敗的 `services/gateway/tests/test_classifier_prompt.py`：schema 等級列舉恰兩級；`build_request` 標記每次不同、16 位十六進位、原文被包在標記之間、原文含當次標記時回報注入；`parse_output` 對 design D2 表四列、列舉外等級（含 `SENSITIVE`）、非 JSON、缺欄位各一例

## 2. 實作

- [ ] 2.1 `services/gateway/src/hybrid_gateway/classifier_prompt.py`（design D1 提示詞逐字、D2、D3、D4）
- [ ] 2.2 探針 `probes/ollama_masked_tuning_probe.py` 新增 `shipped` 變體，提示詞、schema、標記與後檢查全部匯入自 2.1；v2–v5 保留為歷史基準
- [ ] 2.3 以 `shipped` 重跑兩輪，原樣輸出入 `probes/results/2026-10-04-ollama-masked-tuning-shipped.txt`

## 3. 回寫 `risk-gate-mvp`（准入第 5 條：偏離即回提案改稿）

- [ ] 3.1 design D3 合併表插入第 2a 列「等級類別矛盾」（不重排列號）、D3 證偽欄補第二輪探針；D4 原因碼清單加 `MODEL_INCONSISTENT`；D5 等級列舉改兩級；D6 遮罩後送雲端率改門檻 ≥ 80%；未決表第 1 項狀態補「本卡已處理」、第 2 項補 design 未決 1 的延遲讀數
- [ ] 3.2 `risk-gate-mvp` proposal 首屏決策 1 的代價句更新；tasks 3.3 改為「匯入 `classifier_prompt`」；specs 補「等級類別矛盾」情境
- [ ] 3.3 `git grep -n -e 只報讀數 -e 遮罩後送雲端率 -e CLASSIFIER_INVALID_OUTPUT -e MODEL_FLAGGED -- :/` 求全集，逐一改或登記有意不改（紀律 9）

## 4. 驗證

- [ ] 4.1 `make gate-pr` 原樣輸出入 proposal「實錄結果」
- [ ] 4.2 PR 首屏「design 決策 → 實作落點」對照表，自報偏離
