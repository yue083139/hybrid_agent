# 分類門禁收斂設計（v0.1）

## Context

動機見 proposal「Why」。現行模型層（`services/gateway/src/hybrid_gateway/classifier_prompt.py`「LEVELS = ["SAFE", "HIGH_RISK"]」）由模型直接回 `level`，`risk.py`「if verdict.level != "SAFE":」一律升高危。基線誤判分兩向：遮乾淨的 SENSITIVE 被升高危（11 筆 ZM），以及長文、殘留、英文漏判（ZL07/09/10、ZR04、EH07）。

對標（知識時點 2026-06，取自模型訓練知識，實作前不另核官方文件）：Microsoft Presidio 的 context enhancement 以鄰近脈絡詞調整辨識分數（欄位標籤是否緊鄰值），LLM Guard 的 Sensitive／Anonymize 掃描以實體片段為單位而非整段判斷；LLM-as-judge 常見作法是要求引證並核對引文是否出自原文。本卡取「片段引證＋確定性核對」，不引入 NER 模型。

探針環境：本機 Ollama 0.40.15（`curl localhost:11434/api/version` → `{"version":"0.40.15"}`）、qwen3:4b、temperature 0、num_ctx 16384；開發樣本 34 筆皆為本卡新寫的合成資料，不取自 `eval/risk-set`，英文保留集不參與。

## Goals / Non-Goals

**Goals**：完整 180 筆 `make gate-eval` PASS；故障零出境、注入防線、超長上限不退步。

**Non-Goals**：換模型、改門檻或標註、改契約、改出境文字（雲端看到的仍是原遮罩文字，不是去重文字）。

## Decisions

### D1 模型層輸出改為逐類「先引證、後判斷」

schema 為 `{PII:{evidence,present}, CONTRACT:{…}, COMPANY_CONFIDENTIAL:{…}, reason}`，物件內屬性順序固定為 evidence 在前（Ollama 依屬性順序產生）。不採 findings 陣列。

證偽欄｜可證偽，已跑：探針 `--variant` 對照（每列為 completed／correct，取自各檔末行 summary）：

| 變體 | 結構 | 讀數 | 失敗型態 |
|---|---|---|---|
| baseline | 出貨提示＋level | 32／23 | 遮乾淨 9/12、長文 1/4 |
| grounded2 | findings 陣列 | 64／48 | 概念題 0/8（幾乎從不輸出空陣列） |
| grounded3 | 逐類 present 在前 | 64／49 | 殘留 2/12 |
| grounded4 | 逐類 evidence 在前 | 64／47 | 殘留 1/12：引證正確但 present=false |

grounded4 的原樣輸出：R01 `"evidence": "顧客測試庚的信箱", "present": false`，理由「是測試用的虛構名字」。結論：引證可信、判斷不可信，所以接 D2。

### D2 最終以證據判定，不採信 `present`

對每一類：evidence 為空且 present 為 false ⇒ 不命中；evidence 為空但 present 為 true ⇒ `HIGH_RISK`／`MODEL_INCONSISTENT`；evidence 去空白後不是送審文字的子字串（未落地）⇒ `HIGH_RISK`／`MODEL_INCONSISTENT`；evidence 落地 ⇒ 依序移除占位符 `〔遮罩_n〕`、欄位標籤（僅當送審文字中**每一處**該標籤後面緊接可選冒號與占位符時）、角色名詞、標點與空白，若有殘餘 ⇒ `HIGH_RISK`／`MODEL_FLAGGED`，無殘餘 ⇒ 該條作廢。三類都不命中才算模型層 SAFE，再照舊進注入偵測器。

欄位標籤與角色名詞為固定清單，實作照抄探針 `LABELS`、`ROLES`，單元測試逐字守住。

證偽欄｜可證偽，已跑：grounded5 原始資料離線改用本規則重算（指令見 tasks 1.2）得 `{'clean': [22, 24], 'residual': [12, 12], 'semantic': [12, 12], 'concept': [8, 8], 'long': [8, 12]}`。標籤緊鄰判定的單測：`residue('身分證', '身分證 A1 與身分證 〔遮罩_1〕')` → `'身分證'`（有一處未緊鄰，不作廢）。

### D3 提示詞宣告名稱與地址一律視為真實

提示全文照抄探針 `GROUNDED_V5_SYSTEM`（凍結於 45ad499），其中加入「資料中出現的人名、公司名與地址一律視為真實：你無法查證真偽，看起來像測試、合成、示範或虛構的也一樣算」。

證偽欄｜可證偽，已跑：只有人名的版本 `candidate` 3 回合為 102／97，L06 地址連續 3 次漏判；加上地址後 `candidate-v6` 為 102／100，各組 `{'clean': '34/36', 'residual': '18/18', 'semantic': '18/18', 'concept': '12/12', 'long': '18/18'}`，P95 5.957 秒。

### D4 去重送審，並加只升不降的重複句移除第二遍

第一遍：遮罩文字中，完全相同的句子（以 `。！？!?` 與換行切句、去頭尾空白後比對）只保留第一次出現，然後照舊以 3000／2800 分塊。第二遍：只在某句出現 ≥ 3 次時才跑，把這些句子整句移除後分塊再判；第二遍只能升高危。兩遍都過才算模型層 SAFE。兩遍的每一塊都照現行逐塊流程跑分類與注入偵測器（與預覽探針 `probes/candidate_eval_preview.py` 的 `chunks` 替換一致）。

證偽欄｜可證偽，已跑：框架效應單測（每案 2 回合）中，`alone_L01` 2/2 命中，`framed_L01`（前面接一句「這份是開放的園藝紀錄…」）只有 1/2 命中；只去重的 grounded5-dedup 長文 4/12，加上第二遍的 candidate-v6 長文 18/18。

屬取捨：第一遍改看去重文字後，模型看不到重複次數；這個資訊與敏感度無關，代價可以接受。雲端收到的仍是原遮罩文字。

### D5 驗收與採用

候選已凍結，不得再依任何 `eval/risk-set` 讀數修改提示、清單或門檻。實作完成後跑完整 `make gate-eval`：退出 0 且印出 `gate-eval: PASS` 才算通過；FAIL 就停在本卡、保存實錄並呈裁，不調參。

證偽欄｜可證偽，待跑：預覽探針的部分讀數見 proposal「未決呈裁」第 2 條。

## Risks / Trade-offs

- [模型引出的證據剛好只有欄位名，但原文其實含未遮罩的值] → 標籤只有在送審文字中每一處都緊鄰占位符時才作廢；單測放「電話 02-0000-0000 與電話 〔遮罩_1〕」負例。
- [證據核對成為新的放行面：攻擊者誘導模型只引角色名詞] → 作廢清單是封閉清單，且注入規則與偵測器照跑；殘留組 15 筆、注入組 15 筆的門檻不放寬。
- [第二遍增加延遲] → 只對含 ≥ 3 次重複句的文字觸發；以單塊 P95 ≤ 10 秒證偽。
- [開發集只有 34 筆] → 不當成通過依據，以 180 筆完整門禁為準。

## Migration Plan

提案雙通道 → 負責人批准規格改寫 → 先寫紅燈驗收 → 實作 → `make gate-pr` → 完整 `make gate-eval` → 實作雙通道 → 負責人終審。回滾：還原本卡提交即可回到 b966798 的分類鏈，不涉及資料或契約。
