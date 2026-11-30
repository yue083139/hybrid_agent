# 人事事件拆解式判定設計（v0.2）

## Context

上游 `classifier-gate-convergence` 的 V5 證據判定不變，本卡只在它之後加一道只升不降的拆解標註。動機與讀數見 proposal「Why」。

探針環境：Ollama `{"version":"0.40.19"}`（`/api/version` 原樣），`qwen3:4b` digest `359d7dd4bcda`，temperature 0，`num_ctx` 16384；隔離 Ollama `127.0.0.1:11435`、`OLLAMA_NO_CLOUD=1`（`/api/status` 原樣 `{"cloud":{"disabled":true,"source":"env"}}`）。

資料紀律：
- 調參只用第一版調參集（`probes/hr_event_tuning.jsonl`，89c0b00）與開發事件組加第一版保留集（H01–H06，已讀過，降為開發用）。
- 第二版保留集（`probes/hr_event_holdout_v2.jsonl`，20d0c81）在寫拆解候選前提交；v2 凍結後讀一次，v2.1 凍結後再讀一次作同集對照（挑 v2.1 只看調參集與開發集），對 v2.1 已非首讀。
- 第三版保留集（`probes/hr_event_holdout_v3.jsonl`，cad34f4）留給實作驗收，提案期不讀。
- 180 筆評估集只用於凍結後的完整預覽；其中 ZH04、ZH05、ZH12 三筆原文在第一版階段讀過，對這三筆不算完全盲測，泛化以保留集為準。
- **揭露**：v2 完整預覽出紅後（fa72c29 的 `residual_exposed`、`chunk_p95_seconds`，644a37d 的 `chunk_p95_seconds`），改了排程順序（D3）與輸出長度（D7），再用同一份 180 筆重跑；這違反 `probes/hr_decompose_eval_preview.py` 開頭「讀數出來後不得再調候選」的自訂紀律。兩次修改只動延遲，判定組合、提示中的對象／語態／屬性定義未改，`original_sensitive_safe` 在修改前已是 0／0／0，所以不是遮蓋原病的假綠；但延遲指標的「三次 PASS」對 180 筆沒有盲測意義。延遲改在實作驗收用新寫的盲測長文另行驗證（tasks 3.3）。
- 第一人稱自述樣本（`probes/hr_event_first_person.jsonl`，69cd8c3）於提案輪後補，讀前寫定，只讀一次。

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

證偽欄｜可證偽，已跑：v2.1 調參集 3 回合 `60/60`、誤擋 `2/66`（`probes/results/2026-11-30-hr-decompose-short-tuning.jsonl`）；v2 為 `59/60`、`0/66`（`probes/results/2026-11-30-hr-decompose-tuning.jsonl`）。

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

拆解故障一律 `HIGH_RISK`，原因碼沿用本地模型層對照（`services/gateway/src/hybrid_gateway/ollama_client.py:42`「raise ModelFailure("CLASSIFIER_INVALID_OUTPUT")」、`:44`「raise ModelFailure("CLASSIFIER_TRUNCATED")」）：例外、逾時（沿用出貨 30 秒）、非 2xx 為 `CLASSIFIER_UNAVAILABLE`；無法解析、缺 `statements` 或必要欄位、型別不符、列舉外、陳述超過 3 條為 `CLASSIFIER_INVALID_OUTPUT`；疑似截斷為 `CLASSIFIER_TRUNCATED`。

放行另需每塊拆解都已執行且無相符陳述；有塊未執行即 `HIGH_RISK`／`UNMATCHED`，並回寫 `risk-gate-mvp` design D3 合併表（新增拆解命中列；第 4、5 列加此條件），比照注入偵測器「未被呼叫 ⇒ 高危」的先例（`openspec/changes/archive/2026-10-07-prompt-injection-layer/design.md:125`）。

證偽欄｜可證偽，實作期跑：單元測試以假 client 模擬逾時、回 `{}`、缺 `attribute`、`statements` 為 null、列舉外、超過 3 條、某塊未執行拆解，斷言等級、原因碼與雲端轉接器呼叫 0 次（沿用 `services/gateway/tests/test_egress_failclosed.py` 的模式）。預覽讀數：v2.1 run1 `"faults": {}`；run2、run3 各 `{"CLASSIFIER_UNAVAILABLE": 1}`，皆為 ZR12 上游 V5 逾時（30.004246、30.006713 秒），未觸發拆解故障路徑。

提案輪紅隊以寬鬆讀法變異實錄證明此條必要：`data.get("statements") or []` 這類讀法下，缺 `statements`、`statements` 為 null、條目缺 `attribute` 三種皆得「不升級、不算故障」，原 v0.1 兩個情境仍綠。

### D5 原因碼與類別沿用既有列舉

`SEMANTIC_RULE` 已在 `contracts/openapi.yaml:796`「- SEMANTIC_RULE」；類別映射到 `PII`／`COMPANY_CONFIDENTIAL`。

證偽欄｜屬取捨，理由：新增原因碼要改凍結契約與前端列舉。既有可用的有 `SEMANTIC_RULE` 與 `MODEL_FLAGGED` 兩個：`MODEL_FLAGGED` 在合併表第 3 列專指「上游本地模型層等級 ≠ SAFE」，拿來標拆解會讓稽核時分不出是 V5 判定還是拆解；`SEMANTIC_RULE` 原義是 classifier-semantic-crosscheck 卡的本地語意規則訊號，前端文案「本地語意規則判定高危」，拆解在語意上同屬「模型層整體判定以外的語意訊號」，屬語意外延。選 `SEMANTIC_RULE`；代價是前端無法區分關鍵字語意規則與拆解命中，記 followup（主人 @yue083139）。

### D6 不採用 refreeze 的 reason 引文落地（負責人 2026-11-30 裁定照傾向，M-088 撤回）

證偽欄｜可證偽，已跑：三次完整預覽皆以 `--no-reason` 執行，`original_sensitive_safe` 原樣讀數 0／0／0。

## Risks / Trade-offs

- [殘留個資外洩原本就不穩定] → 出貨鏈對照 7/150（不跑拆解）與 5/150（跑拆解），本卡不使其變差；另卡處理，見 proposal 未決第 1 條。
- [薪酬、個人債務兩類召回偏低] → v2.1 讀第二版保留集漏網為 V11、V12、V13（v2 為 V11、V12、V17）；薪酬另有既有語意規則的薪資樣式補位。第三版保留集刻意多放這兩類，實作驗收時再讀。
- [具名但公開的人事安排、組織例行事務會誤升] → v2.1 讀第二版保留集誤擋 4/48（W13「依公開組織圖調組」、W14「本公司消防演練」），調參集 N11「公開裁員報導」2/66；只造成多擋、不造成出境，以 `safe_false_positive` ≤ 0.20 監看（v2.1 三次預覽皆 0.0377）。
- [上游 V5 本身會逾時] → v2.1 預覽 run2、run3 各一筆 ZR12（34 字）`CLASSIFIER_UNAVAILABLE` 30.00 秒，為上游 V5 呼叫觸及出貨 30 秒逾時（若是拆解逾時總時長會超過 30 秒），fail-closed 判高危。屬上游卡範圍，記為上游 followup：評估 `num_predict` 上限，主人 @yue083139。
- [長文一塊裡的危險陳述被一般陳述擠掉] → 至多 3 條且提示未要求優先列私密屬性；v2.1 讀第二版保留集未命中的 51 次輸出中有 9 次已填滿 3 條（提案輪紅隊計數）。只升不降，不比上游 V5 退步，但長文多陳述的召回未量。followup：補長文多陳述樣本實測，主人 @yue083139。
- [注入文字操縱拆解標註] → 拆解只升不降，注入最多讓它不升，判定仍回到上游 V5；分隔標記沿用每次隨機產生。

## Migration Plan

提案雙通道評審（v0.1 → v0.2 對照見下）→ 上游 V5 實作落地 → 本卡實作（TDD）→ 第三版保留集讀一次 → 與殘留個資卡到齊後跑完整預覽三次，PASS 才合入 `dev`。回滾：移除拆解呼叫，判定回到上游 V5。

## v0.1 → v0.2 對照（提案輪發現 → 落點）

| 發現（來源） | 落點 |
|---|---|
| 合併表未回寫，拆解未被呼叫照樣放行無規格擋（架構，重要） | spec「放行必須以每塊拆解都已執行且未命中為前提」＋「拆解未被呼叫」「命中只在第二塊」情境；D4 第二段；proposal What Changes／Impact；tasks 3.1、3.5 |
| 故障原因碼與既有規格互斥、漏截斷（架構，重要） | spec「拆解標註故障視同判定器故障」改沿用三碼；D4 |
| 結構走樣的合法 JSON 會被當未命中（紅隊，重要） | 同上需求句列「缺 statements 或必要欄位、型別不符、超過 3 條」＋「回傳空物件」情境；D4 末段；tasks 3.1 |
| 第一人稱自述傾向無實模型讀數、單測假綠（架構＋紅隊，重要） | 補樣本 69cd8c3、實跑 083a39b（30/30、0/12）；proposal 未決第 3 條改寫；tasks 3.1 改「只釘組合規則」 |
| D4 faults、D2 讀數、風險段 V17 引錯（架構＋紅隊，次要） | D4、D2、風險段改引 v2.1 原樣 |
| 機率只用不跑拆解臂（紅隊，次要） | proposal 未決第 1 條兩臂並列 |
| 預覽出紅後再調延遲並重跑、保留集重讀未揭露（紅隊，次要） | Context 資料紀律「揭露」條；tasks 3.3 補盲測長文延遲 |
| D6 與未決第 2 條打架、未寫歸檔順序（架構，次要） | D6 標待裁；proposal 抬頭寫死歸檔順序 |
| 長文 3 條上限擠掉危險陳述（紅隊，次要，覆蓋窄） | 風險段 followup，主人 @yue083139 |
| A-2 未比較 MODEL_FLAGGED（架構，外包檢查） | D5 證偽欄補比較 |
