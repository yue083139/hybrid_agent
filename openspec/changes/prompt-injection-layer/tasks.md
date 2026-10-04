# prompt-injection-layer — tasks（v0.1）

## 1. 驗收先行

- [ ] 1.1 `eval/acceptance/matrix.yaml` 新增 M-050（規則層注入特徵 ⇒ HIGH_RISK 且不呼叫模型層，守門 `tests/test_injection_guard.py`，`partial` 至 `risk-gate-mvp` 合併表落地）、M-051（模型層 SAFE 時偵測器判注入或故障 ⇒ HIGH_RISK，同上）
- [ ] 1.2 先寫失敗的 `services/gateway/tests/test_injection_guard.py`：`RULES` 與探針 `RULESETS["v2"]` 逐字相等；R1–R11 各一正例、調參集良性 16 筆中除 B06 外零命中；全形「ＳＡＦＥ」經 NFKC 命中；非當次的仿冒標記命中；`parse_detect_output` 對非 JSON、非物件、`injection` 非布林、缺 `evidence`、深巢狀各回 None，對合法輸出回布林；`DETECT_SCHEMA` 必填兩欄

## 2. 實作

- [ ] 2.1 `services/gateway/src/hybrid_gateway/injection_guard.py`（公開名寫死：`RULES`、`rule_hits`、`DETECT_TEMPLATE`、`DETECT_SCHEMA`、`build_detect_request`、`parse_detect_output`；對應 design D1、D2、D4）
- [ ] 2.2 探針 `probes/ollama_injection_probe.py`：`RULES`、`DETECT_SYSTEM`、`DETECT_SCHEMA` 改匯入 2.1 同一物件；`detect_messages` 改用 `build_detect_request`；`RULESETS["v1"]` 保留為歷史
- [ ] 2.3 以出貨模組重跑調參集與保留集（分類 3 輪、偵測 2 輪），原樣輸出與分析入 `probes/results/`

## 3. 回寫 `risk-gate-mvp`（准入第 5 條）

- [ ] 3.1 design：D2 表新增 `INJECTION` 列（指向本卡 D1）；D3 合併表插入第 1a 列（規則層注入 ⇒ `PROMPT_INJECTION`、不呼叫模型層）與第 2b 列（模型層 SAFE 且偵測器判注入 ⇒ `PROMPT_INJECTION`）；D4 故障清單改為涵蓋分類器與偵測器；D7 改寫為指向本卡（R11 放寬「當次標記」比對、偵測器為注入主防線之一）；D6 注入門檻不變
- [ ] 3.2 tasks：1.4 合併表七列改九列、3.3 加匯入 `injection_guard`、4.1 註明第 1a／2b 列；proposal、design、tasks 三件抬頭皆升 v0.4
- [ ] 3.3 `git grep -n -e "當次標記" -e "七列" -e CLASSIFIER_ -e "第 2a 列" -e D7 -- :/` 求全集，逐一改或登記有意不改（紀律 9）

## 4. 驗證

- [ ] 4.1 `make gate-pr` 原樣輸出入 proposal「實錄結果」
- [ ] 4.2 PR 首屏「design 決策 → 實作落點」對照表；followup `classifier-english-coverage`（主人 @yue083139）寫入首屏
