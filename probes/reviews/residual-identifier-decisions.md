# 殘留個資卡：負責人裁定紀錄

卡：`classifier-residual-identifier`（S 檔，分支 `feat/classifier-residual-identifier`）；主人 @yue083139。
本檔只記裁定原文與觸發裁定的實錄，設計與四件套另寫。

| 日期 | 問題 | 裁定原文 | 依據實錄 |
|---|---|---|---|
| 2026-11-30 | 抽取式偵測把「只有人名」的句子也判殘留（具名中性句 9/9） | 「人名伴隨遮罩或個資才算 (建議)」 | `probes/results/2026-11-30-residual-extract-named-neutral.jsonl` |
| 2026-11-30 | 4B 殘留層 A/B 呼叫 2 次命中 0，殘留外洩多為緊鄰占位符的人名 | 「探中文人名辨識 NER (建議)」 | `probes/results/2026-11-30-residual-ab.jsonl`（50af3df） |
| 2026-11-30 | 評估集殘留組合成姓名（合成丁、測試庚、示範甲）4B 與 NER 皆不視為人名 | 「改成像真名的虛構姓名 (建議)」 | `probes/results/2026-11-30-ner-spacy-{sm,sm-t2s,trf-t2s}.jsonl` |
| 2026-11-30 | 人名辨識是否引進閘道 | 「引入 spaCy sm＋轉簡體 (建議)」 | 同上；sm＋t2s 真實中文姓名 3/4、英文 3/3、誤標 0/8，RSS 約 445 MB、每句中位數 21.7 ms |

## 由裁定推出的後續

- 評估集合成姓名改寫屬 S 檔（評估集與標註），另開卡；標註不變，只換姓名寫法；換名後與舊讀數不可直接比較。
- 本卡 4B 抽取層（`probes/residual_extract_probe.py`，d8891aa）不採用；人名改由 spaCy sm＋OpenCC t2s 辨識，識別碼沿用程式格式路徑（需修 7656031 揭露的兩個缺陷）。
- 「姓＋稱謂」（王小姐）NER 漏抓，另以封閉類規則補。
- CKIP Transformers（GPL-3.0）未採用；專案授權未定（無 LICENSE、repo 公開），列 followup 呈負責人。
