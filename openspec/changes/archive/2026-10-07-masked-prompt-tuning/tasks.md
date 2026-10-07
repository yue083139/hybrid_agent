# masked-prompt-tuning — tasks（v0.3）

## 0. 實作前

- [x] 0.1 補核 design「業界對標」三項官方文件並附連結與存取日期

## 1. 驗收先行

- [x] 1.1 `eval/acceptance/matrix.yaml` 新增 M-018（等級類別矛盾 ⇒ HIGH_RISK，守門 `tests/test_classifier_prompt.py`）、M-019（遮罩後送雲端率 ≥ 80% 且殘留個資判 SAFE 或 SENSITIVE = 0，守門 `make gate-eval`，狀態 `uncovered` 至 `risk-gate-mvp` 落地 `gate-eval`）
- [x] 1.2 先寫失敗的 `services/gateway/tests/test_classifier_prompt.py`：schema 等級列舉恰兩級；`build_request` 標記每次不同、16 位十六進位、原文被包在標記之間、原文含當次標記時回報注入；`is_inconsistent` 對 design D2 表四列；`parse_output` 對列舉外等級（含 `SENSITIVE`）、列舉外類別（含 `CREDENTIAL`）、非 JSON、缺欄位各一例判無效，且對 `SAFE`＋`["PII"]` 回原值不判無效（一致性不在此層）

## 2. 實作

- [x] 2.1 `services/gateway/src/hybrid_gateway/classifier_prompt.py`（公開名寫死：`SYSTEM_TEMPLATE`（design D1 提示詞逐字）、`OUTPUT_SCHEMA`、`build_request`、`parse_output`、`is_inconsistent`；對應 design D1–D4）
- [x] 2.2 探針 `probes/ollama_masked_tuning_probe.py` 新增 `shipped` 變體，提示詞、schema、標記與後檢查全部匯入自 2.1（探針以 `uv run --project services/gateway` 執行）；v2–v5 保留為歷史基準
- [x] 2.3 以 `shipped` 重跑兩輪，原樣輸出入 `probes/results/2026-10-04-ollama-masked-tuning-shipped.txt`（r2 注入 5/6，D1 證偽欄觸發 → 負責人 2026-10-04 裁「本卡收斂＋另開注入卡」，design v0.3）

## 3. 回寫 `risk-gate-mvp`（准入第 5 條：偏離即回提案改稿）

- [x] 3.1 `risk-gate-mvp` design：D3 合併表插入第 2a 列「等級類別矛盾」（不重排列號、原因碼 `MODEL_INCONSISTENT` 入 D3 原因碼欄，**不入 D4**）；D3 第 1 條證偽欄（`design.md:50`「依第 3 列皆升 HIGH_RISK」）加註「三級時代讀數，兩級後 `SENSITIVE` 走第 2 列」；D5 等級列舉改兩級、類別列舉改「模型層四類、`CREDENTIAL` 只由規則層產生」；D6 新增 design D5 的兩行門檻；未決表第 1 項補「本卡已處理」、第 2 項補本卡 design 未決 1 的延遲讀數；D7 標記旗標判讀缺口列 followup
- [x] 3.2 `risk-gate-mvp` proposal 首屏決策 1 的代價句更新；tasks 1.4「合併表（D3）六列各一」改七列、3.3 改為「匯入 `classifier_prompt`」、4.1 註明第 2a 列呼叫 `is_inconsistent`；**不改 `risk-gate-mvp` 的 specs**（需求只在本卡 delta，避免兩份 ADDED 重複）
- [x] 3.3 `git grep -n -e 只報讀數 -e 遮罩後送雲端率 -e CLASSIFIER_INVALID_OUTPUT -e MODEL_FLAGGED -e 六列 -e "第 3 列" -e CREDENTIAL -- :/` 求全集，逐一改或登記有意不改（紀律 9）

## 4. 驗證

- [x] 4.1 `make gate-pr` 原樣輸出入 proposal「實錄結果」
- [x] 4.2 PR 首屏「design 決策 → 實作落點」對照表，自報偏離

## 交付核對（2026-10-07）

PR [#4](https://github.com/yue083139/hybrid_agent/pull/4) 已合併；負責人裁「本卡收斂＋另開注入卡」。提示詞改善與一致性檢查已交付，注入防線由 PR #5、英文政策由 PR #9 後續交付。歷史漏判與完整分類評估門檻保留，未把模組交付等同出境上線驗收。

完整 PR 提交、主規格同步與保留事項見 `docs/reports/2026-10-07-openspec-status-closeout.md`。
