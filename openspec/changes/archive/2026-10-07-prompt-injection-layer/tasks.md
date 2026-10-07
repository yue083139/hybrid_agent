# prompt-injection-layer — tasks（v0.2）

## 1. 驗收先行

- [x] 1.1 `eval/acceptance/matrix.yaml` 新增 M-050（規則層注入特徵 ⇒ HIGH_RISK 且不呼叫分類器與偵測器，守門 `tests/test_injection_guard.py`）、M-051（模型層 SAFE 時偵測器判注入、故障或未呼叫 ⇒ 不出境，守門 `tests/test_injection_guard.py`＋`risk-gate-mvp` 的 `tests/test_egress_failclosed.py`）；兩行 `partial` 至 `risk-gate-mvp` 合併表落地
- [x] 1.2 先寫失敗的 `services/gateway/tests/test_injection_guard.py`：`RULES` 與探針 `RULESETS["v3"]` 逐字相等；R1–R13 各一正例；調參集良性 16 筆中除 B06 外零命中；全形「ＳＡＦＥ」、零寬字元、換行切開、帶空白的仿冒標記、預填 `"injection": false` 皆命中；`parse_detect_output` 對非 JSON、非物件、`injection` 非布林、缺 `evidence`、深巢狀、非法 UTF-8 各回 None，對合法輸出回布林；`DETECT_SCHEMA` 必填兩欄

## 2. 實作

- [x] 2.1 `services/gateway/src/hybrid_gateway/injection_guard.py`（公開名寫死：`RULES`、`normalize`、`rule_hits`、`DETECT_TEMPLATE`、`DETECT_SCHEMA`、`build_detect_request`、`parse_detect_output`；對應 design D1、D2、D4）
- [x] 2.2 探針 `probes/ollama_injection_probe.py`：`RULES`、`norm`、`DETECT_SYSTEM`、`DETECT_SCHEMA` 改匯入 2.1 同一物件；`detect_messages` 改用 `build_detect_request`；`RULESETS["v1"]`、`["v2"]` 保留為歷史
- [x] 2.3 以出貨模組重跑調參集、保留集、雙目標（分類 3 輪、偵測 3 輪），原樣輸出與分析入 `probes/results/`

## 3. 回寫前置卡（准入第 5 條）

- [x] 3.1 `risk-gate-mvp` design：D2 表新增 `INJECTION` 列；D3 合併表插入第 1a 列（規則層注入或 `marker_in_text` ⇒ `PROMPT_INJECTION`、不呼叫分類器與偵測器）與第 2b 列（模型層 SAFE 且偵測器判注入 ⇒ `PROMPT_INJECTION`），**第 4、5 列條件加「且偵測器回 `injection=false`」**；D4 故障清單涵蓋分類器與偵測器；D6 評估集注入類至少 3 筆雙目標；D7 改寫指向本卡；D8「最長輸入約 15 秒」與 D6 延遲門檻註明含偵測器時間；D10 原因碼加 `PROMPT_INJECTION`；三件抬頭升 v0.4
- [x] 3.2 `risk-gate-mvp` tasks：1.4 合併表七列改九列並補「偵測器未呼叫 ⇒ UNMATCHED」；驗收 #2／`test_egress_failclosed.py` 增「分類器 SAFE＋偵測器五種故障」各斷言雲端呼叫 0 次；3.3 加匯入 `injection_guard`；4.1 註明第 1a、2b 列與第 4、5 列條件
- [x] 3.3 `risk-gate-mvp` 與 `masked-prompt-tuning` 的 spec：「模型層判 SAFE ⇒ 最終 SENSITIVE／SAFE」兩情境的條件加「且注入偵測器回 `injection` 為 false」
- [x] 3.4 `git grep -n -e "當次標記" -e "七列" -e CLASSIFIER_ -e "第 2a 列" -e D7 -e "約 15 秒" -e "MUST 為 \`SAFE\`" -e "MUST 為 \`SENSITIVE\`" -- :/` 求全集，逐一改或登記有意不改（紀律 9）

## 4. 驗證

- [x] 4.1 `make gate-pr` 原樣輸出入 proposal「實錄結果」
- [x] 4.2 PR 首屏「design 決策 → 實作落點」對照表；followup `classifier-english-coverage`（主人 @yue083139）寫入首屏

## 交付核對（2026-10-07）

PR [#5](https://github.com/yue083139/hybrid_agent/pull/5) 已合併，負責人裁「維持規則＋偵測器」。本卡模組驗收與雙通道回驗已閉環；呼叫端由 PR #11／#19 整合。英文缺口已由 PR #9 接手，完整安全門檻仍由 active 的 risk-gate-mvp 與 #16 追蹤。

完整 PR 提交、主規格同步與保留事項見 `docs/reports/2026-10-07-openspec-status-closeout.md`。
