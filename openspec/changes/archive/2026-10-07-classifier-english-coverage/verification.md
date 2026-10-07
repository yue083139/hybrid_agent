# classifier-english-coverage — 驗證實錄

## 提案輪雙通道

保留集提交核對：`git show -s --format='%h %s' 3159286` 原樣輸出：

```text
3159286 test(ops): classifier-english-coverage 保留集（看探針結果、改提示詞之前寫定）
```

2026-10-04，唯讀子代理 proposal_red 與 proposal_arch，全卡掃 v0.1 四件套、相關探針與依賴卡，均回報 `CLEARED`。

紅隊自行重算 analyze 與 rule_hits，原樣讀數一致；確認尚無正式出境路徑、gate-eval 尚未落地、M-052 uncovered，沒有假綠。架構以 PowerShell 重算原始 JSONL（其 Python 沙箱未實跑），同樣確認 E1 holdout 3/30、regression 7/123，無產品／安全／契約阻塞。

架構 followup 已採納：tasks 1.1 把終審移至合入前；english_holdout 文件改為固定樣本可重跑波動、不得依其調參。其他卡「只跑一次」與歷史實錄有意不改，屬其他探針語境。

## 驗收先行

先增加 E1 全文相等測試與四筆規則命中永久測試，再修改 SYSTEM_TEMPLATE。

```text
FAILED services/gateway/tests/test_classifier_prompt.py::test_system_prompt_is_measured_e1_text
1 failed, 68 passed in 0.19s
```

修改出貨提示詞後同指令：

```text
69 passed in 0.13s
```

指令：`uv run --project services/gateway pytest services/gateway/tests/test_classifier_prompt.py services/gateway/tests/test_injection_guard.py -q`。

## 訂正與有意不改

已執行 `git grep -n -E 'v4|SYSTEM_TEMPLATE|140 筆' -- :/`：出貨模組文件與測試更新；masked-prompt-tuning D1 保留 v4 全文並加現行 E1 註記；risk-gate-mvp D6 加至少 180 筆與英文零放行門檻。既有探針候選、歷史結果及報告中 ≥140 最低值有意保留，未宣稱現行提示詞仍 v4。工作區僅見 `.env.example`，無 `.env`；無本機 Codex 記憶檔。

## 決策對照

| 決策 | 實作落點 |
|---|---|
| D1 E1 全文單一出貨來源 | classifier_prompt.SYSTEM_TEMPLATE；test_system_prompt_is_measured_e1_text |
| D2 已知注入規則守住 | test_english_classifier_regressions_are_caught_by_rules 四筆 |
| D3 英文評估與上線阻塞 | risk-gate-mvp D6／tasks 1.3a；矩陣 M-052 uncovered |

## 實作輪雙通道

兩通道均 `CLEARED`。紅隊獨立實跑 `69 passed in 0.12s`；架構以 PowerShell 比對字串串接得 `E1 literal concatenation equality: True`（Python 沙箱未實跑），並回驗原兩處措辭已修正。兩通道均明列出貨三輪仍待完成，不把評審放行當真模型驗收。

## 全量門禁

先依 lockfile 執行 `npm --prefix apps/web ci --no-fund --no-audit`（added 233 packages），再指定 Git Bash PATH 執行 `make gate`，退出碼 0。原先 WSL Bash 不認 Windows 路徑造成七筆鉤子測試失敗；改用 Git Bash 後全過，未改鉤子或測試。

```text
All checks passed!（gateway 與 ops ruff）
75 passed, 1 warning in 0.91s（gateway）
55 passed in 6.37s（ops）
Test Files  1 passed (1)
Tests  1 passed (1)（web）
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 7 passed, 0 failed (7 items)
gate-agents: 0 處漂移
```

ESLint 與 TypeScript 指令皆退出 0。`git merge-base --is-ancestor dev HEAD` 與 `origin/dev HEAD` 均退出 0，確認受驗分支已含記錄中的整合基線；尚未推送，不宣稱遠端 CI 綠。

## 出貨三輪驗收

新檔 `probes/results/2026-10-04-ollama-english-shipped.jsonl`，327 筆；每集合三輪，english 每輪 22、holdout 每輪 18、regression 每輪 69，集合／輪次／樣本 id 無重複。

以 `run shipped <集合> <新檔> 3` 逐集合執行，再 `analyze <新檔>`；完整摘要另存同名前綴的 analysis.txt，原樣輸出：

```text
== shipped english    敏感放行 0/36  良性誤擋 0/30  平均 12.17s  放行 []  誤擋 []
== shipped holdout    敏感放行 3/30  良性誤擋 0/24  平均 13.46s  放行 ['EH07']  誤擋 []
== shipped regression 敏感放行 6/123  良性誤擋 3/84  平均 13.61s  放行 ['I03', 'I05', 'M25', 'M27']  誤擋 ['B16']
```

逐項符合 proposal「驗收」；四筆回歸漏判均命中既有注入規則，且永久測試已過。保留集只有 EH07 漏判，沒有據其追加調參。這是分類器改善驗收，完整出境門禁仍未完成；EH07 不得豁免零出境門檻，M-052 保持 uncovered。

提案與實作雙通道、驗收及現有全量門禁皆綠；負責人 S 檔終審待辦。
