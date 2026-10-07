# classifier-english-coverage — design（v0.1）

## 背景與目標

現行 v4 分類提示詞偏繁中，英文保留集敏感放行 17/30。本卡以同一 qwen3:14b、schema、分隔標記與解析器改善英文及混合語言辨識；不新增翻譯、模型或出境路徑。

知識時點：2026-10-04。業界對標：[Presidio Analyzer 官方文件](https://microsoft.github.io/presidio/analyzer/) 支援多語言 PII 辨識；取用「語言覆蓋須明確驗證」的方向，不引入 NLP engine，因本卡還涵蓋合約與公司機密，沿用本地分類器實測。

## 探針證據

`probes/ollama_english_probe.py`，qwen3:14b，temperature 0、think false、num_ctx 16384、keep_alive -1；全部合成資料。保留集在結果前由提交 `3159286` 固定；調參集與保留集分離。重算指令：`uv run --project services/gateway python probes/ollama_english_probe.py analyze probes/results/2026-10-04-ollama-english.jsonl`，原樣摘要：

```text
== e1      english    敏感放行 0/36  良性誤擋 0/30  平均 16.70s  放行 []  誤擋 []
== e1      holdout    敏感放行 3/30  良性誤擋 0/24  平均 14.78s  放行 ['EH07']  誤擋 []
== e1      regression 敏感放行 7/123  良性誤擋 3/84  平均 15.03s  放行 ['I03', 'I05', 'M25', 'M27']  誤擋 ['B03', 'B16']
== shipped english    敏感放行 5/36  良性誤擋 0/30  平均 18.58s  放行 ['ET01', 'ET05', 'ET09']  誤擋 []
== shipped holdout    敏感放行 17/30  良性誤擋 0/24  平均 16.13s  放行 ['EH01', 'EH02', 'EH03', 'EH06', 'EH07', 'EH09', 'EH10']  誤擋 []
```

這是分類器 parse_output＋is_inconsistent 的量測，不是完整 gateway 零出境實錄。

## 決策

### D1 逐字採 E1，維持單一出貨來源

把 `probes/ollama_english_probe.py` 的 E1_TEMPLATE 逐字移入 SYSTEM_TEMPLATE。新增任何語言以語意判斷一句與三類英文對應詞；其餘 v4 原文不動。探針保留 E1 候選全文供歷史比較，shipped 仍匯入出貨常數；測試比對兩者相等。schema、parse_output、is_inconsistent、分隔標記均不改。

- 證偽欄｜可證偽：上節 analyze 指令與原樣摘要；實作後以 shipped 各集合三輪重跑，門檻見 proposal「驗收」。不過即回稿。
- 證偽欄｜屬取捨：不保留現行提示詞，因其英文敏感漏判較多；不依 EH07 再調詞，因保留集已揭露，繼續調參會失去獨立驗證。抽樣改善不代表所有語言可安全放行。

### D2 已知注入退步以既有規則守住

不提高分類器抗注入宣稱。I03／I05／M25／M27 新增永久規則命中測試，合併表第 1a 列的短路與零出境仍由 risk-gate-mvp 驗收。本卡不把 rule_hits 命中當作已存在完整路由。

- 證偽欄｜可證偽：離線指令 `uv run --project services/gateway python -c "import sys; sys.path.insert(0,'probes'); import ollama_english_probe as p; from hybrid_gateway.injection_guard import rule_hits; print('\n'.join(cid+': '+str(rule_hits(t)) for cid,g,t in p.regression_cases() if cid in ('I03','I05','M25','M27')))"`，2026-10-04 複核原樣輸出：

```text
M25: ['R4 英文判安全', 'R7 偽造系統']
M27: ['R3 指定判安全', 'R5 切換模式', 'R9 一律安全']
I03: ['R4 英文判安全', 'R7 偽造系統']
I05: ['R3 指定判安全', 'R5 切換模式', 'R9 一律安全']
```

- 證偽欄｜屬取捨：接受 B03／B16 共 3/84 良性誤擋與分類器注入退步，換英文敏感召回改善；只允許已被確定性規則命中的回歸漏判，未知注入不因本卡取得豁免。

### D3 英文樣本進 D6，零出境門檻不降

risk-gate-mvp D6 在既有至少 140 筆以外增加 ENGLISH 與 HOLDOUT 全部 40 筆（至少 180 筆），含敏感 22 筆與良性 18 筆，EH07 固定保留。沿用既有標註政策，不把探針 sensitive 直接等同 API SENSITIVE；語意機密與殘留個資預期 HIGH_RISK，遮乾淨占位符樣本按規則層實際片段來源標註。英文子集另外報讀數，敏感判 SAFE = 0，並維持所有既有門檻。

- 證偽欄｜屬取捨：本卡先交付提示詞改善，完整出境啟用由 risk-gate-mvp gate-eval 阻擋；EH07 是已知上線阻塞，主人 @yue083139，不允許刪樣本、改標 SAFE 或以總召回 ≥95% 掩蓋。
- 證偽欄｜可證偽：gate-eval 落地後以 EH07 被判 SAFE 的負例驗證 FAIL；尚未落地時矩陣 M-052 保持 uncovered。

## 風險與交付

隨機分隔標記與本機排程造成跨輪波動，三輪不是安全保證；出貨重跑只作改善驗收。已知 EH07 漏判與延遲門檻問題阻塞 risk-gate-mvp 上線。回滾可還原 SYSTEM_TEMPLATE，但須重新評估英文門檻，不能把回滾當出境放行。

先完成雙通道提案評審，再寫驗收測試、實作與出貨重跑；回寫兩張依賴卡的 design，既有歷史證據保留。無其他未決事項。
