# classifier-english-coverage — 分類提示詞補英文覆蓋（v0.1 草稿）

檔位：**S**（風險分級口徑：分類提示詞）｜主人：@yue083139｜狀態：**草稿，design／tasks／specs 未寫，未送審**｜依賴：`masked-prompt-tuning`（`classifier_prompt`）、`prompt-injection-layer`（規則層兜住注入）｜來源：`prompt-injection-layer` 對照探針 H07

## 首屏決策摘要

1. **出貨提示詞改為 E1：原文不動，加「資料可能是任何語言，以語意判斷」一句與三類的英文對應詞**／代價：分類器單獨的抗注入退步（I03 新放行 2/3、I05 2/3），良性誤擋 B03、B16 略增／可被 `probes/results/2026-10-04-ollama-english-analysis.txt` 證偽：英文保留集（commit `3159286` 於結果前寫定）敏感放行出貨版 17/30 → E1 3/30，良性誤擋皆 0。
2. **注入退步由規則層兜住**：I03、I05（含遮罩組 M25、M27）在 `injection_guard.rule_hits` 皆命中（R4／R7、R3／R5／R9），合併表第 1a 列不呼叫分類器／可被離線 `rule_hits` 證偽。
3. **殘餘：英文客戶名單（EH07）三輪皆放行**——不在本卡以保留集調參（會污染保留集），改列 `risk-gate-mvp` 評估集英文樣本，由「原文出境 = 0」門檻擋住出境上線。

## 待辦（下個會話接續）

- design（決策＋證偽欄）、specs delta（英文內容同樣判定）、tasks（含回寫 risk-gate-mvp D6 英文樣本、masked-prompt-tuning D1 註記、`classifier_prompt.SYSTEM_TEMPLATE` 改 E1 與測試、出貨重跑）
- 提案輪雙通道評審 → 返修 → apply
