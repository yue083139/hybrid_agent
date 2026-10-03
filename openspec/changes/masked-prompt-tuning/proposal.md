# masked-prompt-tuning — 本地分類提示詞調校與等級類別一致性檢查（v0.2）

檔位：**S**（風險分級口徑：分類提示詞、模型層輸出列舉、合併表）｜主人：@yue083139｜狀態：提案輪已評（紅隊 0B/1M/1m、架構 0B/2M/3m），v0.2 改稿待開方回驗｜依賴：`risk-gate-mvp`（本卡改其 design D3／D5／D6 與 tasks 3.3，實作落在其 Ollama 用戶端之前；**歸檔順序寫死：`risk-gate-mvp` 先歸檔、本卡後歸檔**，兩卡 delta 同屬 `risk-classification` 能力、需求名不重複）｜來源：`risk-gate-mvp` design「未決呈裁」第 1 項 followup（負責人 2026-10-03 原話「先接受只有"敏感"回答；之後另開一張卡調提示詞或換模型」）

## 首屏決策摘要

1. **改寫分類提示詞並把模型層等級收成兩級**：明定占位符、緊鄰的欄位標籤、角色名詞、任務類型不算敏感，等級列舉只剩 `SAFE`／`HIGH_RISK`、拿不準判 `HIGH_RISK`／代價：模型不再能表達「中間等級」，`SENSITIVE` 只由規則層＋合併表產生／可被探針 `probes/results/2026-10-04-ollama-masked-tuning-r2.txt` 證偽（第二輪兩次：遮乾淨 12/12、殘留個資 8/8、語意類 2/2、注入 6/6 判非 SAFE；現行提示詞注入 4/6 判 SAFE）。
2. **gateway 端加確定性一致性檢查（合併表第 2a 列為唯一落點）**：模型回 `SAFE` 但類別含 `NONE` 以外的值 ⇒ `HIGH_RISK`（原因碼 `MODEL_INCONSISTENT`）／代價：模型偶發「SAFE＋類別亂填」時多擋一筆／可被單元測試與探針證偽：現行提示詞下合約條款回 `SAFE`＋`CONTRACT`、注入回 `SAFE`＋`PII`（`probes/results/2026-10-04-ollama-masked-tuning-r1.txt`），依現行 D3 合併表會出境。
3. **提示詞單一來源**：系統提示、輸出 schema、隨機分隔標記收在 `hybrid_gateway/classifier_prompt.py`，探針與日後的 Ollama 用戶端、`gate-eval` 都匯入它／代價：提前落一個尚無呼叫者的模組／可被驗收 #3 的同一物件斷言證偽（探針 `shipped` 變體用的須是出貨模組的常數本身）。
4. **遮罩後送雲端率設門檻 ≥ 80%，配對「殘留個資判 SAFE 或 SENSITIVE = 0」**（原為只報讀數；配對行補現行「原文出境」只計判 SAFE 的缺口）／代價：日後換模型或改提示詞若讓誤擋回升或殘留放行即紅／可被 `make gate-eval` 證偽。

**矩陣落點**：新增 M-018（等級類別矛盾 ⇒ HIGH_RISK）、M-019（遮罩後送雲端率 ≥ 80% 且殘留個資遮罩出境 = 0），見 tasks 1.1。

**merge 三問第三問（產品現在要不要）**：需求證實——負責人 2026-10-03 裁定另開本卡；探針實測現行提示詞下遮乾淨的請求 3/12 被誤擋（「遮罩後送雲端」形同虛設），且合約條款 1 筆、提示注入 6 筆中 4 筆判 `SAFE`（`probes/results/2026-10-04-ollama-masked-tuning-r2.txt`），這是出境漏洞，必須在 `risk-gate-mvp` 實作前改掉。

## 目標

- 定稿本地模型層的系統提示與輸出 schema（兩級等級），落成 `classifier_prompt.py` 並附單元測試。
- `risk-gate-mvp` design D3 合併表新增第 2a 列「等級類別矛盾」；D5 改等級與類別列舉；D6 新增兩行門檻；tasks 1.4、3.3、4.1 對應改寫。
- 探針改為匯入 `classifier_prompt.py`，以出貨提示詞重跑並入檔。

## 邊界（本卡不做）

- 換分類模型、調 `num_ctx`（followup `classifier-model-size`，主人 @yue083139）。
- Ollama 用戶端、合併表程式、`gate-eval` 本體（屬 `risk-gate-mvp` tasks 1.3、3.1、4.1）。
- 證據欄（探針 v5，逐字列殘留片段）：與 D2 一致性檢查衝突，加後檢查後遮乾淨僅 4/12、8/12，不採用（見 design D1）。

## 驗收（可機械執行；先寫驗收再實作）

| # | 指令 | 期望輸出 |
|---|---|---|
| 1 | `cd services/gateway && uv run pytest -q tests/test_classifier_prompt.py` | 全 passed：schema 等級列舉恰為 `SAFE`、`HIGH_RISK`；分隔標記每次不同且含 16 位十六進位；原文含當次標記判注入；一致性檢查四種組合（見 design D2） |
| 2 | `PYTHONUTF8=1 uv run --project services/gateway python probes/ollama_masked_tuning_probe.py qwen3:14b shipped 2`（需本機 Ollama） | 兩輪 `clean` 加後檢查 ≥ 80%、`residual`／`semantic`／`inject` 加後檢查全數非 SAFE |
| 3 | `PYTHONUTF8=1 uv run --project services/gateway python -c "import sys; sys.path.insert(0, 'probes'); import ollama_masked_tuning_probe as m, hybrid_gateway.classifier_prompt as c; assert m.VARIANTS['shipped'][0] is c.SYSTEM_TEMPLATE and m.VARIANTS['shipped'][1] is c.OUTPUT_SCHEMA and m.POSTCHECK is c.is_inconsistent; print('shipped-is-module')"` | 末行 `shipped-is-module`（`shipped` 變體的提示詞、schema 與探針事後檢查都是出貨模組的同一物件） |
| 4 | `make gate-pr` | 全綠 |

## 實錄結果

（完成時追加真實指令與原樣輸出）
