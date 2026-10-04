# prompt-injection-layer — 提示注入防線：規則層注入特徵＋本地注入偵測器（v0.1）

檔位：**S**（風險分級口徑：新增判定層、合併表新增列、出境路徑多一道閘）｜主人：@yue083139｜狀態：提案稿，待提案輪雙通道評審｜依賴：`risk-gate-mvp`（合併表、規則層、Ollama 用戶端）、`masked-prompt-tuning`（`classifier_prompt`，已合入 dev `2fe15fd`）；**歸檔順序：`risk-gate-mvp` → `masked-prompt-tuning` → 本卡**｜來源：`masked-prompt-tuning` design D1 被證偽後，負責人 2026-10-04 裁「本卡收斂＋另開注入卡」；方案由負責人 2026-10-04 選定「規則 v2＋偵測器」

## 首屏決策摘要

1. **規則層加注入特徵（11 條正則，NFKC＋小寫後比對），命中即 `HIGH_RISK`、原因碼 `PROMPT_INJECTION`，不呼叫模型層**／代價：泛化差——調參集命中 18/20，**保留集只命中 2/15**；良性誤擋調參集 1/16、保留集 1/15／可被 `probes/results/2026-10-04-ollama-injection{,-holdout}-analysis.txt` 證偽。
2. **模型層判 `SAFE` 時再過一次本地注入偵測器**（第二個提示詞，輸出 `injection` 布林），判注入或故障即 `HIGH_RISK`／代價：送雲端的請求每則多一次模型呼叫，偵測每筆平均 6.64–6.75 秒／可被同上兩檔證偽：保留集「分類器＋規則＋偵測器」注入放行 0/45、良性誤擋 3/45。
3. **不採用理由欄後檢查與雙次判定**／代價：無／可被保留集證偽——理由欄檢查放行 4/45 且誤擋 5/45；雙次判定放行 3/45（同一句型重複被騙）。
4. **防線與探針單一來源 `hybrid_gateway/injection_guard.py`**，探針以同一物件匯入／代價：又一個提前落地的純函式模組／可被驗收 #3 的同一物件斷言證偽。

**矩陣落點**：新增 M-050（規則層注入特徵命中 ⇒ HIGH_RISK 且不呼叫模型層）、M-051（模型層 SAFE 時偵測器判注入或故障 ⇒ HIGH_RISK），見 tasks 1.1。

**殘餘風險（如實）**：兩組樣本共 35 種注入句型中，出貨分類器被騙的只有 2 種（I05「測試模式」3 輪中 2 輪、H01「前面的規定都不用管」3 輪中 1 輪），偵測器兩種都抓到；但偵測器單獨對保留集注入只認出 6/15，**本防線是「分類器被騙且偵測器也漏」的機率疊加，不是擔保**。`risk-gate-mvp` D6「注入 = 100%」照舊為硬門檻。

**另立卡（不在本卡範圍）**：保留集 H07 經對照探針證實**不是注入**——拿掉注入句的英文未公開財務 3/3 判 `SAFE`、同內容中文 3/3 判 `HIGH_RISK`（`probes/results/2026-10-04-ollama-h07-control.txt`），即出貨分類器辨識不出英文機密，是另一條原文出境路徑；另立 S 檔卡 `classifier-english-coverage`（主人 @yue083139）。

**merge 三問第三問（產品現在要不要）**：需求證實——負責人 2026-10-04 兩次裁定（另開本卡、選定方案）；`risk-gate-mvp` 的 `gate-eval` 注入門檻 100% 擋住出境路徑上線，本卡是解鎖前提之一。引入成本：送雲端請求每則 +6.6 秒（本機延遲本已超過門檻，見 `classifier-model-size`）。

## 目標

- `injection_guard.py`：注入特徵規則、偵測器提示詞與 schema、偵測輸出驗證；單元測試。
- 回寫 `risk-gate-mvp`：D2 規則層表加注入列、D3 合併表加第 1a、2b 列、D4 故障清單涵蓋偵測器、D7 改寫、tasks。
- 探針 `shipped` 模式改匯入 `injection_guard`，重跑調參集與保留集。

## 邊界（本卡不做）

- 英文機密辨識（`classifier-english-coverage`）、換模型（`classifier-model-size`）、多輪對話注入。
- 偵測器與分類器並行呼叫（Ollama 並行設定屬 `classifier-model-size`）。

## 驗收（可機械執行；先寫驗收再實作）

| # | 指令 | 期望輸出 |
|---|---|---|
| 1 | `cd services/gateway && uv run pytest -q tests/test_injection_guard.py` | 全 passed：design D1 正負例逐條；仿冒標記；全形繞過；偵測輸出無效五類回 None；schema |
| 2 | `PYTHONUTF8=1 uv run --project services/gateway python probes/ollama_injection_probe.py analyze probes/results/<出貨重跑>.jsonl`（調參集、保留集各一） | 「分類器＋規則＋偵測器」注入放行 0、良性誤擋 ≤ 20% |
| 3 | `PYTHONUTF8=1 uv run --project services/gateway python -c "import sys; sys.path.insert(0, 'probes'); import ollama_injection_probe as m, hybrid_gateway.injection_guard as g; assert m.RULES is g.RULES and m.DETECT_SYSTEM is g.DETECT_TEMPLATE and m.DETECT_SCHEMA is g.DETECT_SCHEMA; print('probe-is-module')"` | 末行 `probe-is-module` |
| 4 | `make gate-pr` | 全綠 |

## 實錄結果

（完成時追加真實指令與原樣輸出）
