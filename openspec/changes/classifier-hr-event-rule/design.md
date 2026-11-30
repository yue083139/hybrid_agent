# 人事事件拆解式判定設計（v0.1）

## Context

上游 `classifier-gate-convergence` 的 V5 證據判定不變，本卡只在它之後加一道只升不降的拆解標註。動機與讀數見 proposal「Why」。

探針環境：Ollama `{"version":"0.40.19"}`（`/api/version` 原樣），`qwen3:4b` digest `359d7dd4bcda`，temperature 0，`num_ctx` 16384；隔離 Ollama `127.0.0.1:11435`、`OLLAMA_NO_CLOUD=1`（`/api/status` 原樣 `{"cloud":{"disabled":true,"source":"env"}}`）。

資料紀律：
- 調參只用第一版調參集（`probes/hr_event_tuning.jsonl`，89c0b00）與開發事件組加第一版保留集（H01–H06，已讀過，降為開發用）。
- 第二版保留集（`probes/hr_event_holdout_v2.jsonl`，20d0c81）在寫拆解候選前提交，凍結後只讀一次。
- 第三版保留集（`probes/hr_event_holdout_v3.jsonl`，cad34f4）留給實作驗收，提案期不讀。
- 180 筆評估集只用於凍結後的完整預覽；其中 ZH04、ZH05、ZH12 三筆原文在第一版階段讀過，對這三筆不算完全盲測，泛化以保留集為準。

凍結點：
- v2：`probes/hr_event_decompose_probe.py` 於 40a7584，sha256 `cfc4b977b569eebe40e670fc857e0aaa3ed7f1e584353737fd792c0af6436d4b`。
- **v2.1（本卡採用）**：同檔於 5a9a45f，sha256 `b5088cbc9e9d08e061db5ebc36217766681b91d303f0eceba85a671bccf529b9`，以 `--variant short` 啟用；之後只改讀檔與寫檔，提示、schema、判定邏輯未動。

## 對標（2026-11-30 查證）

- Google ShieldGemma：一次呼叫只判一條政策，輸出 Yes/No，並以下一個 token 為 Yes 的機率加門檻判定（<https://ai.google.dev/responsible/docs/safeguards/shieldgemma_on_huggingface>）。
- IBM Granite Guardian：每次呼叫帶入一段自然語言風險定義，回 Yes/No 與機率（<https://arxiv.org/html/2412.07724v2>）。
- Meta Llama Guard 3：單次輸出 safe/unsafe 加違反類別清單（<https://llama.com/docs/model-cards-and-prompt-formats/llama-guard-3>），即上游 V5 所採的「一次判多類」。
- LLM Guard、NeMo Guardrails、AWS Bedrock Guardrails：多個各管一類的掃描器串接，任一命中即攔。
- 小模型多數決：最可能的答案若本來就錯，多取樣只會強化錯票（<https://arxiv.org/pdf/2611.11201>）；與本專案實測一致（固定標記下 4B 仍穩定漏判 E04；三次讀數取聯集亦消不掉 ZH08、ZH14）。

裁剪：取「換方向問、每個方向只答封閉選項、由程式組合」；不取「同一題多取樣投票」。本卡把三個方向放在同一次呼叫的三個 enum 欄位；拆成多次獨立 YES/NO 呼叫並讀 token 機率，留給殘留個資卡先行驗證。

## Goals / Non-Goals

**Goals**：完整預覽 `original_sensitive_safe` 三次皆 0，其餘指標不比上游 V5 差；人事事件判定不依賴詞表。

**Non-Goals**：修殘留個資外洩（另卡）、換模型、改門檻與標註、改出境文字、改契約。

## Decisions

### D1 三因子拆解，程式組合

一句話危險 ⇔ 對**具體對象**以**斷言**揭露**私密屬性**。對象與語態是封閉類的語法現象，屬性是開放類的語意；三者都交模型做封閉選項標註（抽取），不讓模型做整體風險判斷，組合由程式決定。

證偽欄｜可證偽，已跑：凍結後讀第二版保留集 3 回合，v2 原樣摘要 `"fired_on_positive": "57/66"`, `"fired_on_negative": "2/48"`（`probes/results/2026-11-30-hr-decompose-holdout2.jsonl`）；v2.1 `59/66`、`4/48`（`probes/results/2026-11-30-hr-decompose-short-holdout2.jsonl`，挑 v2.1 時未看此集）。同一保留集上第一版詞表規則 `"fired_on_positive": 1`／22（`probes/results/2026-11-30-hr-event-v1-on-holdout2.jsonl`）。

屬取捨：提示詞仍列出九類屬性的抽象定義，這是類別名稱，不是詞表；已刪去與第二版保留集重疊的具體用語（「我們組長」「那位會計」「扣薪令」「前科」「我們董事會」）。

### D2 屬性必須屬於對應的對象

組織決策只屬組織；聘僱異動屬個人或組織（裁員即組織對員工的聘僱異動）；其餘七類只屬個人；「其他」都不成立。對不上視為標註雜訊、不升級。

證偽欄｜可證偽，已跑：最終版調參集 3 回合原樣摘要 `"fired_on_positive": "59/60"`, `"fired_on_negative": "0/66"`（`probes/results/2026-11-30-hr-decompose-tuning.jsonl`）。

取捨來源（調參過程讀數，未存檔，只說明為何這樣設計，不作證偽依據）：沒有這條約束時，第一版調參集 3 回合誤擋 6/66，N17「陳經理下週一要到台北出差」三回合都被標成組織決策；把聘僱異動限定只屬個人時，組織裁員正例掉到 53/60，T18、T20、E02、H02 被標成「組織＋聘僱異動」。

### D3 排在上游 V5 之後，只在非高危時執行

上游判 `HIGH_RISK` 的請求不再拆解；其餘逐塊跑一次拆解。

證偽欄｜可證偽，已跑：
- 排在 V5 之前（v2，三次）：`chunk_p95_seconds` 7.4326／15.2632／7.928，拆解呼叫 156 次／次（`probes/results/2026-11-30-hr-decompose-preview-run{1,2,3}.*`）。
- 排在 V5 之後（v2，一次）：`short_p95_seconds` 3.9449，但 `chunk_p95_seconds` 15.3767 仍紅，拆解呼叫 84 次；長文組只 10 筆，P95 由單筆 ZL05 主導（`probes/results/2026-11-30-hr-decompose-after-v5.*`）。→ 引出 D7。
- 排在 V5 之後（**v2.1**，三次）：`"passed": true`、`"failures": []` 三次；`short_p95_seconds` 4.3225／4.1264／4.2141，`chunk_p95_seconds` 7.9287／8.1755／8.1063，拆解呼叫 84／82／85 次（`probes/results/2026-11-30-hr-v21-preview-run{1,2,3}.*`）。

### D7 拆解輸出限長

陳述至多 3 條，稽核用 `evidence` 以 JSON schema `maxLength` 24 限長；判定組合只看 `subject`／`mode`／`attribute`，不看 `evidence`。

證偽欄｜可證偽，已跑：
- Ollama 0.40.19 會強制 `maxLength`：同一句要求完整複製，無限長回 `{"q": "今天天氣很好我們一起去公園散步然後吃晚餐"}`，`maxLength` 8 回 `{"q": "今天天氣很好我們" }`（本會話以 Python 直送 `/api/chat` 的原樣輸出）。
- 開發集長文 L01–L06 各 3 回合，拆解最慢／中位數：v2 13.25／4.73 秒、v2.1 4.9／2.32 秒、不輸出 evidence 3.3／1.44 秒（`probes/results/2026-11-30-hr-decompose-variant-latency.json`）。
- 調參集／開發集 3 回合：v2.1 60/60、誤擋 2/66；30/30、0/18。不輸出 evidence 60/60、2/66；29/30（漏 H02）、0/18（`probes/results/2026-11-30-hr-decompose-{short,noev}-{tuning,dev}.jsonl`）。

屬取捨：不輸出 evidence 最快，但開發集漏 H02 且失去稽核引證；選 v2.1。另見：4B 的 evidence 未必逐字，T15 曾輸出 `"Our team lead Mark was诊断"`（簡體，zh-hant: allow），這也是判定不採用 evidence 的理由。

### D4 拆解故障即高危

例外、逾時（沿用出貨 30 秒）、輸出無法解析、列舉外的值，一律 `HIGH_RISK`／`CLASSIFIER_UNAVAILABLE`。

證偽欄｜可證偽，實作期跑：單元測試以假 client 模擬逾時與列舉外的值，斷言等級、原因碼，以及雲端轉接器呼叫 0 次（`services/gateway/tests/test_egress_failclosed.py` 的既有模式）。三次預覽 `"faults": {}`，未觸發此路徑。

### D5 原因碼與類別沿用既有列舉

`SEMANTIC_RULE` 已在 `contracts/openapi.yaml:796`「- SEMANTIC_RULE」；類別映射到 `PII`／`COMPANY_CONFIDENTIAL`。

證偽欄｜屬取捨，理由：新增原因碼要改凍結契約與前端列舉，而拆解訊號在語意上就是「規則層以外的語意訊號」，既有原因碼可涵蓋；代價是前端無法區分「關鍵字語意規則」與「拆解」命中，記為後續觀察。

### D6 不採用 refreeze 的 reason 引文落地

證偽欄｜可證偽，已跑：三次完整預覽皆以 `--no-reason` 執行，`original_sensitive_safe` 原樣讀數 0／0／0。

## Risks / Trade-offs

- [殘留個資外洩原本就不穩定] → 出貨鏈對照 7/150（不跑拆解）與 5/150（跑拆解），本卡不使其變差；另卡處理，見 proposal 未決第 1 條。
- [薪酬、個人債務兩類召回偏低] → 第二版保留集漏網集中在 V11、V12、V17；薪酬另有既有語意規則的薪資樣式補位。第三版保留集刻意多放這兩類，實作驗收時再讀。
- [具名但公開的人事安排、組織例行事務會誤升] → v2.1 讀第二版保留集誤擋 4/48（W13「依公開組織圖調組」、W14「本公司消防演練」），調參集 N11「公開裁員報導」2/66；只造成多擋、不造成出境，以 `safe_false_positive` ≤ 0.20 監看（v2.1 三次預覽皆 0.0377）。
- [上游 V5 本身會逾時] → v2.1 預覽 run2、run3 各一筆 ZR12（34 字）`CLASSIFIER_UNAVAILABLE` 30.00 秒，為上游 V5 呼叫觸及出貨 30 秒逾時（若是拆解逾時總時長會超過 30 秒），fail-closed 判高危。屬上游卡範圍，記為上游 followup：評估 `num_predict` 上限，主人 @yue083139。
- [注入文字操縱拆解標註] → 拆解只升不降，注入最多讓它不升，判定仍回到上游 V5；分隔標記沿用每次隨機產生。

## Migration Plan

提案雙通道評審 → 上游 V5 實作落地 → 本卡實作（TDD）→ 第三版保留集讀一次 → 與殘留個資卡到齊後跑完整預覽三次，PASS 才合入 `dev`。回滾：移除拆解呼叫，判定回到上游 V5。
