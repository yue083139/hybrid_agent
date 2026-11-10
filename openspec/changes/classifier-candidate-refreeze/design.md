# 分類候選重新凍結設計（v0.1）

## Context

上游 `classifier-gate-convergence` 的 D1–D4 不變；本卡只補一條證據來源。動機與原樣輸出見 proposal「Why」。探針環境同上游：Ollama 0.40.15、qwen3:4b、temperature 0、num_ctx 16384。調參組 E01–E10 與保留集 H01–H06 皆為本卡新寫合成資料，於看候選結果前一次寫定（edfb1cb）；`eval/risk-set` 只用於最後的完整預覽，不用於調參。

對標（知識時點 2026-06，取自模型訓練知識）：LLM-as-judge 的引證核對常把判斷理由中的引文一併對照原文；本卡取其「引文必須出自原文」一半，不採信理由的結論。

## Goals / Non-Goals

**Goals**：完整 180 筆預覽 PASS，且開發集各組不較上游 V5 退步。

**Non-Goals**：改提示、換模型、改門檻或標註、改出境文字。

## Decisions

### D1 不改提示字句

證偽欄｜可證偽，已跑：V7 提示（`GROUNDED_V7_SYSTEM`，引證不以含具體值為前提、清單補事件類）2 回合 88／80，各組 `{'clean': '23/24', 'residual': '10/12', 'semantic': '12/12', 'concept': '8/8', 'long': '10/12', 'event': '10/12', 'event_safe': '7/8'}`；殘留與長文較 V5（18/18、18/18）退步，E04 仍兩輪漏判。原樣輸出 L06：`"reason": "資料中提到的地址 '示範市樣本街 1 號' 是虛構的示範地址…"`，證據仍留空。結論：4B 違背「一律視為真實」的指示與字句無關，不再調字句。

### D2 reason 引文落地只升不降

擷取 reason 中六種引號內片段；每段以上游 `residue` 處理（未落地回 None 視為不算，作廢後空字串不算，有殘餘即命中）。與 evidence 判定為「或」關係，所以只可能新增命中。

證偽欄｜可證偽，已跑：以 V5 既有原始輸出離線重算（`reason_flagged` 規則，不呼叫模型）：上游開發集 3 回合 102／100 不變，`{'clean': '34/36', 'residual': '18/18', 'semantic': '18/18', 'concept': '12/12', 'long': '18/18'}`，未新增誤擋；事件組 20／20（V5 原為 17）。凍結後實跑 `candidate_r` 保留集 2 回合 12／12。

屬取捨：模型若在 reason 引任務字句（V7 下 C11 曾引 "generic welcome note"）會多誤擋；V5 下開發集未見，由完整預覽的遮罩送雲端率與 SAFE 誤擋門檻證偽。

### D3 驗收

凍結於 9ee6201（`probes/classifier_grounded_probe.py` sha256 `fd19e1bc…75f7db26`、`probes/candidate_eval_preview.py` sha256 `8fe777fe…25e858a7`）。完整預覽 `gate-eval: PASS` 才回寫上游；FAIL 停在本卡、不調參。

證偽欄｜可證偽，已跑，已證偽：完整預覽 FAIL（`masked_cloud_rate` 0.7333、`residual_exposed` 2），讀數見 proposal 未決第 1 條。

## Risks / Trade-offs

- [攻擊者讓模型在 reason 引一段無害原文以觸發誤擋] → 只造成多擋、不造成出境，屬可用性而非外洩；以 SAFE 誤擋門檻監看。
- [reason 引文被截斷（模型輸出長度上限）] → 截斷只會少命中，回到上游 evidence 判定，不比上游差。
- [調參組由評估集失敗型態啟發] → 樣本與文字皆新寫；另設保留集，並以 180 筆完整預覽為準。

## Migration Plan

預覽 PASS → 回寫上游四件套 → 兩卡合併送提案雙通道 → 上游 tasks 2.x 起照走。回滾：還原本卡提交。
