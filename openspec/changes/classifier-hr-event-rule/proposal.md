# 人事事件拆解式判定提案（v0.2）

檔位：S；主人：@yue083139；上游：`classifier-gate-convergence`（V5 證據判定，未實作）；本卡分支 `feat/classifier-hr-event-rule` 疊在 `feat/classifier-8b-eval` 之上；狀態：提案定稿輪雙通道已評（紅隊 0B/2M/4m、架構 0B/3M/2m），v0.2 改稿後原通道回驗皆 CLEARED，提案輪閉環；負責人 2026-11-30 裁未決三條皆照傾向（對話原文「照傾向」）；候選 v2.1 凍結於 5a9a45f；未實作。

歸檔順序（寫死）：`risk-gate-mvp` → `classifier-gate-convergence` → 本卡；本卡 spec delta 建立在前兩張的 `risk-classification` 需求之上，順序反了會落在沒有上游需求的主規格。

## 決策摘要

- 判據改成「**具體對象 × 斷言 × 私密屬性**」三個因子，由本地 4B 只做封閉選項標註（至多 3 條陳述，稽核用引證限 24 字），組合規則由 gateway 程式判定；屬性不用詞表窮舉。代價是上游判非高危的請求多一次模型呼叫，可被完整預覽 `short_p95_seconds`／`chunk_p95_seconds` ≤ 10 證偽（三次原樣 4.32／4.13／4.21、7.93／8.18／8.11）。
- 屬性必須屬於對應的對象：組織決策只屬組織，聘僱異動屬個人或組織，其餘只屬個人；對不上就當標註雜訊、不升級。代價是模型把對象標錯時會漏，可被第三版保留集正例命中率證偽。
- 只升不降，接在上游 V5 判 SAFE（或 SENSITIVE）之後執行；拆解故障一律判 `HIGH_RISK`，原因碼沿用本地模型層故障對照（不可用／無效輸出含缺欄位與型別不符／疑似截斷）；放行還要求每塊拆解都已執行且未命中，否則 `UNMATCHED`。代價是拆解故障會多擋，可被「拆解故障或未執行 ⇒ 雲端轉接器呼叫 0 次」的負例測試證偽。
- 原因碼沿用 `SEMANTIC_RULE`，類別映射到既有的 `PII`／`COMPANY_CONFIDENTIAL`，不動 `contracts/`；不換模型、不改門檻與標註。

矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-089（人事事件拆解只升不降、拆解故障或未執行零出境）。

## Why

上游 V5 三次完整評估都卡在 `original_sensitive_safe`（4／4／3；`probes/results/2026-11-11-variance-v5-run{2,3}.summary.json` 與上游 run1），其中 ZH08、ZH14 三次都判 SAFE。這兩筆都是沒有規則能命中的人事事件句，例如「員工合成己試用期考核不通過，主管建議終止聘僱」。換 8B 開發集反而退步（75/88，事件組 7/12；`probes/results/2026-11-30-8b-v5-dev.jsonl`），負責人 2026-11-30 裁：「8B 不採用，開語意規則補人事事件」。

第一版詞表規則（`probes/hr_event_rule_probe.py`，凍結於 5294e21）在自己的調參集上 20/20，但換成新寫的第二版保留集只剩 **1/22**（`probes/results/2026-11-30-hr-event-v1-on-holdout2.jsonl` 原樣摘要 `"positives": 22, "fired_on_positive": 1, "negatives": 16, "fired_on_negative": 0`），證實窮舉詞表只是記住了調參集的寫法。負責人 2026-11-30 指示：「從第一性原理出發，少用正規的方法窮舉」。

## What Changes

- `classifier_prompt.py` 新增拆解標註的系統提示與 JSON schema，三個欄位 `subject`／`mode`／`attribute` 皆為封閉 enum，另附逐字 `evidence` 供稽核。
- `risk.classify` 在上游 V5 逐塊判定結束、結果不是 `HIGH_RISK` 時，對遮罩後全文逐塊跑一次拆解標註；任一條陳述符合組合規則即判 `HIGH_RISK`／`SEMANTIC_RULE`。
- 回寫 `risk-gate-mvp` design D3 合併表：新增拆解命中列（`HIGH_RISK`／`SEMANTIC_RULE`），第 4、5 列（`SENSITIVE`／`SAFE`）加「每塊拆解已執行且無相符陳述」條件；比照 prompt-injection-layer 卡為注入偵測器補「未被呼叫 ⇒ 高危」的先例（`openspec/changes/archive/2026-10-07-prompt-injection-layer/design.md:125`）。
- 規則層、憑證、注入、既有語意規則、超長、路由、雲端出境文字全部不變。

## Capabilities

### New Capabilities

無。

### Modified Capabilities

- `risk-classification`：新增「人事事件拆解標註只升不降」「拆解屬性與對象相符的定義」「放行必須以每塊拆解都已執行且未命中為前提」「拆解標註故障視同判定器故障」四條需求。

## Impact

`services/gateway/src/hybrid_gateway/classifier_prompt.py`、`risk.py` 及其單元測試；`eval/acceptance/matrix.yaml`；`openspec/changes/risk-gate-mvp/design.md` D3 合併表。不改 API、契約、前端與 migration。依賴上游 `classifier-gate-convergence` 的 V5 實作先落地。

## 未決呈裁（負責人 2026-11-30 裁：三條皆照傾向，對話原文「照傾向」）

1. **完整預覽三次 PASS，但 `residual_exposed` 的 0 是機率事件**。v2.1 三次 `failures` 皆 `[]`（`probes/results/2026-11-30-hr-v21-preview-run{1,2,3}.summary.json`）。但在出貨鏈上，不跑拆解時殘留組 15 筆 × 10 回合外洩 7/150，跑拆解 5/150（`probes/results/2026-11-30-hr-chain-interference.jsonl`）；換算一次 180 筆評估 `residual_exposed` 為 0 的機率：跑拆解臂 (1−5/150)^15 ≈ 60%、連續三次約 22%；不跑拆解臂 (1−7/150)^15 ≈ 49%、連續三次約 12%。我傾向：本卡驗收只認「`original_sensitive_safe` 三次皆 0、其餘指標不較上游 V5 變差」，不把這三次 0 當成殘留已修；殘留外洩另開 S 檔卡，用「是否含未遮罩識別碼」YES/NO 方向處理；上游 V5、本卡、殘留卡三者到齊並跑完整預覽 PASS 後才合入 `dev`。**阻塞合入，不阻塞送審**。
2. **refreeze 卡的 candidate_r（reason 引文落地，M-088）不再需要**：本卡三次預覽都帶 `--no-reason`，已達成 `original_sensitive_safe` 0。我傾向把 `classifier-candidate-refreeze` 標成不採用，M-088 撤回；design D6 依此裁定定案。不阻塞。
3. **第一人稱自述**（例如「我上週確診，幫我寫請假信」）：凍結提示未明列說話者本人。提案輪後補第一人稱樣本（69cd8c3，讀前寫定），v2.1 實跑 3 回合原樣摘要 `"fired_on_positive": "30/30"`, `"fired_on_negative": "0/12"`（`probes/results/2026-11-30-hr-v21-firstperson.jsonl`）：4B 會把自述的「我」標為特定個人，自述的中性事務與泛用提問不升級。我傾向接受此行為：自述的健康、考績、薪資等同樣是私密屬性，判 `HIGH_RISK` 只在本機處理，不因說話者是當事人就出境；凍結提示不改。單元測試只釘組合規則（假 client 測不到模型標註），模型行為以上述實錄與實作期第三版保留集監看。不阻塞。
