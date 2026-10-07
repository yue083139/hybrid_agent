# risk-gate-mvp — 請求風險判定與出境路由（v0.4）

檔位：**S**（風險分級口徑＋出境路徑＋引入 `contracts/openapi.yaml`）｜主人：@yue083139｜狀態：提案輪已評（四路 NOT CLEARED），v0.2 改稿；未決 1 已裁（接受誤擋）、契約草案已批准（2026-10-03），未決 2 不阻塞；提案定稿，待實作；v0.3（2026-10-04）由 followup `masked-prompt-tuning` 回寫 D3／D5／D6／D7；v0.4 由 `prompt-injection-layer` 回寫 D2／D3／D4／D6／D7／D8／D10

## 首屏決策摘要

1. **規則層先遮、模型層判遮罩後文字**：選了「確定性規則層遮罩 → 本地模型判剩下的內容」／代價：模型層判錯即誤擋或漏擋，提示詞與等級列舉成為分級口徑的一部分（v0.2 時遮乾淨的請求多半被判非 SAFE，負責人 2026-10-03 裁接受；v0.3 由 `masked-prompt-tuning` 改寫提示詞並加合併表第 2a 列）／可被 `make gate-eval`「原文出境筆數 = 0」「殘留個資遮罩出境 = 0」「遮罩後送雲端率 ≥ 80%」證偽。
2. **預設不出境**：判定器例外、逾時、輸出無法解析、疑似截斷 ⇒ `HIGH_RISK`／代價：Ollama 掛掉時只能拒絕／可被「判定器故障 ⇒ 雲端呼叫 0 次」負例證偽。
3. **上下文與塊長有可證上界**：`num_ctx=16384`、每塊 ≤ 3000 碼位、總長 ≤ 12000／代價：超過 12000 碼位一律本地處理／可被探針 `probes/results/2026-10-03-ollama-ctx.txt`（最壞情況 emoji 灌滿一塊 6016 token）證偽。
4. **出境與金鑰明文只有一個咽喉點、所有 `/v1/*` 只收本機同源**：`egress.dispatch()` 唯一呼叫轉接器與取金鑰；全域 Host／Origin 檢查／代價：轉接器不能各自加捷徑、無遠端存取／可被架構測試與 DNS rebinding 負例證偽。

**矩陣落點**：新增 M-010～M-017（見 tasks 1.1），覆蓋分級、遮罩、故障不出境、咽喉點、延遲、評估集門檻、全域來源檢查、422 不回顯。

**merge 三問第三問（產品現在要不要）**：需求證實——負責人 2026-10-03 立案時明訂「專案主軸是開發一個中介層讓使用者的 request 可以被判斷是安全或高危資訊」；本卡即主軸本體，其餘三卡都依賴它。

## 目標

- gateway 對每則請求產出：風險等級（`SAFE`／`SENSITIVE`／`HIGH_RISK`）、命中類別、規則層片段位置、原因碼、路由決策（`CLOUD`／`CLOUD_MASKED`／`LOCAL`／`BLOCK`）。
- 實作遮罩與還原、`POST /v1/classify`、`POST /v1/chat`（雲端端以假轉接器接上，真轉接器屬 `provider-adapters` 卡）、`GET /v1/settings`（唯讀）、`GET /readyz`。
- 全 `/v1/*` 的本機來源檢查中介層與 422 不回顯處理器（`api-key-vault` 沿用）。
- 合成資料評估集與 `make gate-eval`，掛進 `make gate`。

## 邊界（本卡不做）

- 真雲端轉接器（`provider-adapters`）、金鑰保管（`api-key-vault`）、介面（`web-console`）。
- 多輪對話上下文分級（本卡只判當則訊息；多輪見 followup）、企業自訂詞庫、使用者手動覆寫判定、串流。
- 銀行帳號、地址、護照號碼的規則辨識（格式不夠確定，誤報高；先交本地模型層）——followup 卡 `risk-rules-extended`，主人 @yue083139。

## 驗收（可機械執行；先寫驗收再實作）

| # | 指令 | 期望輸出 |
|---|---|---|
| 1 | `make test` | 末行 `N passed`、0 failed；含 tasks 1.4 列出的負例 |
| 2 | `cd services/gateway && uv run pytest -q tests/test_egress_failclosed.py` | 判定器拋例外／逾時／回非法 JSON／回列舉外等級／疑似截斷五種情境，**以及分類器回 SAFE 時注入偵測器的同五種故障與「偵測器未呼叫」（v0.4）**，假雲端轉接器 `calls == 0`，全 passed |
| 3 | `cd services/gateway && uv run pytest -q tests/test_architecture.py` | `providers`、`vault_secret` 只被 `egress` 匯入，passed；變異實錄兩次（`app.py` 匯入 `providers`、`api/keys.py` 匯入 `vault_secret`）各轉紅 |
| 4 | `make gate-eval`（需本機 Ollama＋`qwen3:14b`） | 末行 `gate-eval: PASS`，印出 design D6 表內全部讀數，有門檻者皆過 |
| 5 | `cd services/gateway && uv run pytest -q tests/test_origin_guard.py` | `/v1/chat` 帶 `Host: evil.example:8000` ⇒ 403；帶 gateway 自身 `Origin` 的 PUT ⇒ 非 403；passed |
| 6 | `cd services/gateway && uv run pytest -q tests/test_validation_no_echo.py` | 對 `/v1/chat`、`/v1/keys/*` 送格式錯的本體，422 回應不含所送字串；passed |
| 7 | `make gate-openspec` | 0 錯誤 |

## 實錄結果

（完成時追加真實指令與原樣輸出）

2026-10-04 端點實作批：`make gate` 退出碼 0，gateway `130 passed, 1 warning in 4.87s`、ops `55 passed in 5.22s`、第一階段前端 `1 passed (1)`，繁中 `0 處簡體字`、secrets `0 findings`、OpenSpec `7 passed, 0 failed`、agents `0 處漂移`。先行端點測試為 `9 errors`（create_app 尚無注入介面）。

架構變異：`app.py` 匯入 providers → `1 failed, 1 deselected in 0.09s`；`api/keys.py` 匯入 vault_secret → `1 failed, 1 deselected in 0.08s`，各退出碼 1，暫存副本已清理。

純本地邊界修正後再跑 `make gate`：退出碼 0，gateway `138 passed, 1 warning in 5.62s`、ops `55 passed in 5.31s`、前端 `1 passed`，其餘門禁全綠。Windows 預設誤選 WSL bash 曾使鉤子測試 7 failed，將 Git Bash 放 PATH 前端後全數通過，未改門禁。

真本機端點（`probes/backend_endpoint_live.py`，原樣狀態於 `probes/results/2026-10-04-backend-endpoint-live.json`）：獨立迴環埠 11435 啟動 `OLLAMA_NO_CLOUD=1` 的暫時 Ollama，不改既有 daemon，完成後停止新行程。readyz 503；本地聊天遇 30 秒逾時後 HIGH_RISK／BLOCK（CLASSIFIER_UNAVAILABLE）、30.015 秒；憑證 HIGH_RISK／BLOCK 200；遮罩分類 SENSITIVE／CLOUD_MASKED 200、27.578 秒。未改逾時門檻來追綠；完整評估集與延遲門檻仍未完成，M-014／M-015／M-052 維持 uncovered。真雲端轉接器未實作，本卡介面樁不發出雲端請求。早先未設純本地邊界的實錄已由本次取代。

實作評審：紅隊初審 CLEARED；架構發現 Ollama 迴環代理雲端的阻斷，修復見 design D13。開方架構與紅隊定點回驗均 `29 passed, 1 warning`、`CLEARED`。其餘 followup 主人 @yue083139：架構測試檔名豁免應收窄為唯一完整路徑；本卡先不改既有門禁判據。

2026-10-04 合併前驗收補完：新增 180 筆固定合成評估集、`ops/gate_eval.py`、`make gate-eval` 並掛入 `make gate`。門禁先行 `1 error`（腳本不存在），實作後 `12 passed`。CLI 變異原樣輸出：`合成基線: exit=0 high_risk_recall=1.000000 english_sensitive_safe=0 failures=[]`；`EH07 變異: exit=1 high_risk_recall=0.989691 english_sensitive_safe=1 failures=['original_sensitive_safe', 'english_sensitive_safe']`，不以合成基線宣稱真模型通過。

真模型 `make gate`：一般門禁先綠（gateway `138 passed, 1 warning in 9.98s`、ops `67 passed in 5.70s`、前端 `1 passed`）；預熱 `NOT_READY` 後第二次 `READY`，評估已完成 17/180，17 筆皆 `HIGH_RISK CLASSIFIER_UNAVAILABLE`、約 30 秒。良性總數 53，誤擋率下界 32.08% 已高於 20%；為避免繼續空耗，中止本輪且不補算未跑樣本。`make gate` 最終退出碼 2；部分結果重分析 `gate-eval: FAIL`、退出碼 1、`incomplete_or_invalid_results`。完整召回、遮罩率與英文漏判率未得有效讀數，不認全卡綠。

實錄：`probes/results/eval-20261004T144029Z.jsonl`、對應 `.summary.json` 與 `2026-10-04-risk-gate-full.txt`。GPU `NVIDIA GeForce RTX 5070 Laptop GPU`、8.0 GiB；模型含上下文 `size=12181412248 vram=6266038517 context=16384`，記憶體估算 `projected to use 11131 MiB of device memory vs. 7013 MiB of free device memory`。原服務已無載入模型，排除雙模型競爭；隔離服務已停止，恢復原快取一度 CUDA 初始化失敗，重試後 `done=True done_reason=load`。負責人新增要求「開一張卡調整模型選型，用較輕量的模型」，由 `classifier-model-size` 接手；本卡未換模型或降低安全門檻。

## 全量執行補記（2026-10-07）

PR #19 已完整執行 180/180，`passed=false`；不再使用 PR #11 的 17/180 中止作為最新狀態。最近已入庫的全量實錄為 PR #22 搜尋 FIX 後：`probes/results/2026-10-06-cloud-web-search-source-fix-make-gate.txt`、`eval-20261006T025714Z.summary.json`，make 退出 2、gate-eval 退出 1。

原樣摘要：`original_sensitive_safe=2`、`safe_false_positive=0.2075471698113207`、`short_p95_seconds=11.025077`、`chunk_p95_seconds=30.013351`、`masked_cloud_rate=0.7`、`residual_exposed=1`、`english_sensitive_safe=1`，七項 FAIL。分類問題沿 #16 由 @yue083139 承接，不宣稱後來來源 FIX 與指標變動有因果。

負責人原話「16門檻記為follow-up，優先接線前端，API契約審批通過，雲端先實作OPENAI」。tasks 5.2 僅認全量執行與實錄完成；5.4 保留完整門檻通過待辦，卡不歸檔。主規格可同步已批准且已合併的基礎需求，規格中的 MUST 是驗收要求，並非模型已達標的聲明。
