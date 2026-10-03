# risk-gate-mvp — 請求風險判定與出境路由（v0.1）

檔位：**S**（風險分級口徑＋出境路徑＋引入 `contracts/openapi.yaml`）｜主人：@yue083139｜狀態：提案待評審

## 首屏決策摘要

1. **兩層判定、規則層先跑**：選了「確定性規則層（毫秒級）→ 本地模型層（Ollama，秒級）」／代價：每則非短路請求多 4–9 秒／可被 `make gate-eval` 的延遲讀數證偽（熱機 P95 > 10 秒即推翻）。
2. **SENSITIVE 只在有可遮罩片段時成立**：語意層判出的合約／公司機密，或規則層找不到片段的 PII，一律升 `HIGH_RISK`／代價：誤升級使部分請求失去雲端能力／可被評估集的 SAFE 誤擋率證偽。
3. **預設不出境**：判定器例外、逾時、輸出無法解析 ⇒ `HIGH_RISK`／代價：Ollama 掛掉時所有請求只能本地答或拒絕／可被「判定器故障 ⇒ 雲端呼叫 0 次」負例證偽。
4. **出境只有一個咽喉點**：所有雲端呼叫只能經 `egress.dispatch()`／代價：轉接器不能各自加捷徑／可被架構測試（`providers` 只被 `egress` 匯入）證偽。

**矩陣落點**：新增 M-010～M-015（見 tasks 1.1），覆蓋分級、遮罩、故障不出境、咽喉點、延遲、評估集門檻。

**merge 三問第三問（產品現在要不要）**：需求證實——負責人 2026-10-03 立案時明訂「專案主軸是開發一個中介層讓使用者的 request 可以被判斷是安全或高危資訊」；本卡即主軸本體，其餘三卡都依賴它。

## 目標

- gateway 對每則請求產出：風險等級（`SAFE`／`SENSITIVE`／`HIGH_RISK`）、命中類別、規則層片段位置、原因碼、路由決策（`CLOUD`／`CLOUD_MASKED`／`LOCAL`／`BLOCK`）。
- 實作遮罩與還原、`POST /v1/classify`、`POST /v1/chat`（雲端端以假轉接器接上，真轉接器屬 `provider-adapters` 卡）、`GET /readyz`。
- 合成資料評估集與 `make gate-eval`，掛進 `make gate`。

## 邊界（本卡不做）

- 真雲端轉接器（`provider-adapters`）、金鑰保管（`api-key-vault`）、介面（`web-console`）。
- 多輪對話上下文分級（本卡只判當則訊息；多輪見 followup）、企業自訂詞庫、使用者手動覆寫判定、串流。
- 銀行帳號、地址、護照號碼的規則辨識（格式不夠確定，誤報高；先交本地模型層）——followup 卡 `risk-rules-extended`，主人 @yue083139。

## 驗收（可機械執行；先寫驗收再實作）

| # | 指令 | 期望輸出 |
|---|---|---|
| 1 | `make test` | 末行 `N passed`、0 failed；含 tasks 2.x、3.x、4.x 列出的負例 |
| 2 | `cd services/gateway && uv run pytest -q tests/test_egress_failclosed.py` | 判定器拋例外／逾時／回非法 JSON／回列舉外等級四種情境，假雲端轉接器 `calls == 0`，全 passed |
| 3 | `cd services/gateway && uv run pytest -q tests/test_architecture.py` | `hybrid_gateway.providers` 只被 `hybrid_gateway.egress` 匯入，passed；變異實錄：在 `app.py` 加一行匯入 providers ⇒ 該測試轉紅 |
| 4 | `make gate-eval`（需本機 Ollama＋`qwen3:14b`） | 末行 `gate-eval: PASS`，且印出 `HIGH_RISK 召回`、`SAFE 誤擋率`、`熱機 P95` 三個讀數，皆過 design D6 門檻 |
| 5 | `make gate-openspec` | 0 錯誤 |

## 實錄結果

（完成時追加真實指令與原樣輸出）
