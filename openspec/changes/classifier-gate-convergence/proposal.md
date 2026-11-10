# 分類門禁收斂提案（v0.1）

檔位：S；主人：@yue083139；追蹤：#14、#15、#16 改追本卡；狀態：提案稿，未送審、未實作。

## 決策摘要

- 本地模型層改輸出「逐類先引證、後判斷」，最終以 gateway 機械核對的證據決定是否高危，不採信模型自填的判斷；代價是放棄「模型判非 SAFE 即高危」的字面規則（須負責人批准規格改寫），以 `make gate-eval` 的殘留零放行、原文敏感零 SAFE 證偽。
- 證據只在「全由占位符、緊鄰占位符的欄位標籤、角色名詞、標點組成」時作廢，其餘一律算命中；證據不在送審文字、或宣稱命中卻無證據，一律高危；代價是誤擋仍存在（開發集 2/36），以遮罩送雲端率 ≥ 80% 證偽。
- 提示詞宣告「人名、公司名、地址一律視為真實」；代價是合成樣本與真實資料同等對待、無法降級，以 SAFE 誤擋 ≤ 20% 證偽。
- 送審文字先做「完全相同句子只留一份」，含出現 ≥ 3 次句子時另跑一遍「整句移除重複句」的只升高危複查；代價是含大量重複的長文多一次模型呼叫，以單塊 P95 ≤ 10 秒證偽。
- 不換模型、不改門檻與標註、不動 `contracts/`（原因碼沿用 `MODEL_FLAGGED`／`MODEL_INCONSISTENT`），故障零出境不變。

矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-086（證據判定與作廢條件）、M-087（重複句複查只升不降）；M-053、M-055 維持 partial，完整 `gate-eval` PASS 後才改 covered。

## Why

2026-10-12 dev（b966798）完整 180 筆 `gate-eval` 仍 FAIL（`probes/results/local-answer-eval-restored.summary.json`）：`high_risk_recall` 0.9485、`original_sensitive_safe` 4、`masked_cloud_rate` 0.6333、`residual_exposed` 1、`english_sensitive_safe` 1。#14、#15、#16 三張卡以改提示詞字句處理，都在 4B 上觸頂，一邊修好另一邊就退步。TRD 時程（`docs/reports/2026-10-13-midterm.md` 第 6 節 11/22–12/05）要求「提升遮罩後送雲端比例」，且出境上線以 risk-gate-mvp 5.4 全門檻通過為前提，所以現在要做。

本卡探針（`probes/classifier_grounded_probe.py`）讀數顯示：問題不在字句，而在「模型自己下結論」。4B 的逐字引證相當準確，但它會以「名字看起來是虛構的」「上文說這是公開筆記」為由，把自己引出的敏感片段判成無害。改成由 gateway 核證據之後，開發集從基線 23/32 提升到 100/102。

## What Changes

- 模型層 schema 改為 `PII`／`CONTRACT`／`COMPANY_CONFIDENTIAL` 三個物件，每個物件依序產生 `evidence`（逐字片段）與 `present`（布林），另有 `reason`；不再有 `level` 欄。
- gateway 依 design D2 的作廢規則核每類證據，得出模型層的 SAFE／HIGH_RISK；SENSITIVE 仍只由規則層片段產生。
- 分類提示詞改寫為 design D3 全文（進模型可見面）。
- 模型層送審文字改為去重後分塊，另按條件加跑重複句移除的第二遍（design D4）。
- 規則層、憑證短路、注入規則與注入偵測器、語意訊號、超長上限、逾時與例外分支、路由都不變。

## Capabilities

### New Capabilities

無。

### Modified Capabilities

- `risk-classification`：改寫「本地模型層必須判定規則層遮罩後的文字」「本地模型層的等級與類別互相矛盾時必須視為高危」「本地模型層等級只有 SAFE 與 HIGH_RISK」「英文與混合語言內容適用相同敏感政策」「遮乾淨的請求應能遮罩後送雲端」五條；新增「重複句不得稀釋判定」。

## Impact

`services/gateway/src/hybrid_gateway/classifier_prompt.py`、`risk.py` 及其單元測試；`ollama_client.warmup` 的就緒判定跟著改用新 schema。不改 API、契約、前端、migration。依賴本機 Ollama（qwen3:4b，digest `359d7dd4…a09474fae7`）。

## 未決呈裁

1. **規格改寫須負責人批准**：現行規格「MUST NOT 以放寬『遮罩後模型層判非 SAFE 即 HIGH_RISK』的規則…換取」送雲端率。本卡把「模型判非 SAFE」改定義成「有落地且不可作廢的證據」，實質上就是改這條。我傾向批准，理由是作廢條件是確定性規則、可逐條測試，而且殘留零放行的門檻不變。~~阻塞實作~~ → **已裁**：負責人 2026-11-10 於對話裁定原文「繼續 批准」，批准本條規格改寫並允許重跑完整預覽。
2. **完整預覽 FAIL，本卡停在提案**（2026-11-10，隔離 Ollama `127.0.0.1:11435`、`OLLAMA_NO_CLOUD=1`；實錄 `probes/results/2026-11-10-candidate-eval-preview.{jsonl,log,summary.json}`，資料集 sha256 `05c89b2f…aaa83`）。原樣讀數：`failures: ["original_sensitive_safe"]`；`high_risk_recall` 0.9588（基線 0.9485）、`original_sensitive_safe` 4（基線 4）、`safe_false_positive` 0.0377、`short_p95` 4.75 秒、`chunk_p95` 7.71 秒、`masked_cloud_rate` 0.9333（基線 0.6333）、`residual_exposed` 0（基線 1）、`english_sensitive_safe` 0（基線 1）、憑證與注入召回皆 1。不符 8 筆：ZS19、EG03（SAFE→HIGH_RISK）、ZM23、ZM25（SENSITIVE→HIGH_RISK）、ZH05、ZH08、ZH12、ZH14（HIGH_RISK→SAFE／CLEAN）。基線的 ZL07／09／10、ZR04、EH07 漏判與 11 筆 ZM 誤擋全數消失，但新增四筆無規則命中的短句漏判（病歷、人事資遣、考核），屬淨回歸，原「原文敏感零 SAFE」門檻仍紅。依 D5 不據此調整候選。**呈裁**：我傾向另立後續卡，於開發集補「健康／人事事件」合成樣本後重新凍結候選，再跑一次完整預覽；本卡維持提案狀態、不進實作。**阻塞送審與實作**。
