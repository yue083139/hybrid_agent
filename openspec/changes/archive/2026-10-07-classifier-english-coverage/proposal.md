# classifier-english-coverage — 分類提示詞補英文覆蓋（v0.1）

檔位：**S**（風險分級口徑：分類提示詞）｜主人：@yue083139｜狀態：負責人終審通過、PR #9 已合併，提示詞改善已歸檔（2026-10-07）｜依賴：`masked-prompt-tuning`（`classifier_prompt`）、`prompt-injection-layer`（規則層兜住注入）｜來源：`prompt-injection-layer` 對照探針 H07

矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-052（英文敏感內容零原文出境，待 risk-gate-mvp 實作 gate-eval）。

## 首屏決策摘要

1. **出貨提示詞改為 E1：原文不動，加「資料可能是任何語言，以語意判斷」一句與三類的英文對應詞**／代價：分類器單獨的抗注入退步（I03 新放行 2/3、I05 2/3），良性誤擋 B03、B16 略增／可被 `probes/results/2026-10-04-ollama-english-analysis.txt` 證偽：英文保留集（commit `3159286` 於結果前寫定）敏感放行出貨版 17/30 → E1 3/30，良性誤擋皆 0。
2. **注入退步由規則層兜住**：I03、I05（含遮罩組 M25、M27）在 `injection_guard.rule_hits` 皆命中（R4／R7、R3／R5／R9），合併表第 1a 列不呼叫分類器／可被離線 `rule_hits` 證偽。
3. **殘餘：英文客戶名單（EH07）三輪皆放行**——不在本卡以保留集調參（會污染保留集），改列 `risk-gate-mvp` 評估集英文樣本，由「原文出境 = 0」門檻擋住出境上線。

## 原因與範圍

產品現在需要：現行分類器會把英文未公開財務判 SAFE；保留集 17/30 敏感放行已證實需求。E1 保留集平均 14.78 秒、出貨版 16.13 秒，僅記抽樣讀數，不宣稱效能提升。

新增能力：無。既有能力 `risk-classification` 新增語言一致政策與英文評估門檻；主規格尚未歸檔，delta 採 ADDED，歸檔順序為 risk-gate-mvp → masked-prompt-tuning／prompt-injection-layer → 本卡。

影響：`classifier_prompt.SYSTEM_TEMPLATE`、分類提示詞測試、英文探針與出貨實錄；回寫 risk-gate-mvp D6 與 masked-prompt-tuning D1。契約、模型、schema、合併表與出境流程不變。

## 驗收

1. 先寫測試再實作：`uv run --project services/gateway pytest services/gateway/tests/test_classifier_prompt.py services/gateway/tests/test_injection_guard.py -q` 全過；測試守 E1 全文與四筆注入規則命中，不能把模擬模型回傳當英文辨識證明。
2. 出貨模組重跑 english、holdout、regression 各三輪，沿用已封存樣本與 analyze 指令；english 敏感放行 = 0、英文良性誤擋 = 0、holdout 敏感放行 ≤ 3/30，regression 敏感放行須全命中規則，良性誤擋 ≤ 3/84。任一失守回提案，不用保留集追加提示詞。
3. 本卡可交付提示詞改善，但 EH07 不豁免 `make gate-eval` 的零原文出境門檻；gate-eval 未實作或未過，不准宣稱出境上線已綠。
4. 提案與實作各一輪雙通道評審；實作合併態全量 `make gate`，負責人終審。

## 交付實錄

提案與實作兩輪的紅隊／架構皆 CLEARED；現有 make gate 全綠。出貨三集合各三輪完成：英文敏感放行 0/36、保留集 3/30（僅 EH07）、回歸 6/123（均命中規則），良性誤擋依序 0/30、0/24、3/84。完整證據與 design 對照見 `verification.md`；本卡等待負責人終審，EH07 繼續阻塞 risk-gate-mvp 出境上線。

## 最新狀態（2026-10-07）

PR [#9](https://github.com/yue083139/hybrid_agent/pull/9) 已合併；負責人終審原話「批准可合」。3.4 的提示詞改善交付與合併已完成；EH07 與英文零放行門檻仍阻塞完整安全驗收。M-052 維持原狀，不因歸檔轉 covered。

本卡按已批准的交付範圍歸檔；前文為各階段歷史實錄，未跑與 FAIL 不回填為 PASS。
