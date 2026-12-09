# 本機分類模型貼合裝置：降上下文、閒置卸載、起棧前推薦模型 v0.2

版本：v0.2（提案輪雙通道評審返修＋負責人 2026-12-09 追加裁定）
檔位：S（風險分級口徑：分類上下文、塊長、分類模型選擇；本機回答路徑；`contracts/` 新增端點）；主人：@yue083139；狀態：提案定稿 v0.2（開方 agent 回驗兩通道 CLEARED）；契約差異待批。
評審閉環否：提案輪紅隊 NOT CLEARED（0B/3M/3m）、架構 NOT CLEARED（0B/2M/1m），v0.2 已逐條落藥方或呈裁（design「v0.2 返修對照」）；開方 agent 回驗紅隊 CLEARED、架構 CLEARED，followup 三條已併入稿內。測試與門禁綠否：提案前探針四支已跑（原樣輸出見 design「探針實錄」）；`make gate-docs` 於本批提交前跑。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-170～M-178，皆 uncovered，守門皆「計畫新增」；不改既有行。

1. 選「分類與注入偵測 `num_ctx` 16384→8192、塊長 3000→1500（步距 1300、重疊 200），截斷線由同一常數推導」／代價：長訊息塊數約翻倍，單次變快／可被「1500 個無合併的 4 位元組碼位使 `prompt_eval_count ≥ 7168` 而未判 `CLASSIFIER_TRUNCATED`」證偽。
2. 選「`keep_alive` 由常駐改 `"10m"`，重新載入失敗或逾時沿用 fail-closed」／代價：閒置後首則慢 3～6 秒；首次自硬碟冷讀可能逾 30 秒而判高危（可覆寫）／可被「卸載後重新載入失敗時任一路徑出境」證偽。
3. 選「本機回答與分類同用 8192、不設生成上限；偵測生成溢出（`prompt_eval_count＋eval_count ≥ num_ctx`）時在回答後附固定提示；輸入超過 3000 碼位才改 16384」／代價：長思考可能溢出（4b 實測 7266 token 僅餘 869）而答非所問，只能事後提示／可被「溢出案未附提示」或「≤3000 碼位的請求帶 16384」證偽。
4. 選「`make dev` 依序：雲端停用檢查→裝置適配（候選先過本地 GGUF 檢查、量 `size`／`size_vram`／熱機延遲）→以選定模型取代單一設定物件→既有存在性檢查、預載、驗證、gateway（含重啟）；未明示模型時採推薦、明示照用；不下載候選」／代價：首次起棧多約 30 秒量測／可被「只裝 1.7b 卻呼叫 `/api/pull`」「預載模型與 gateway 所用不同」「`size_vram<size` 的候選被推薦」證偽。
5. 選「顯卡預算比例（預設 40%）放進設定頁，新增 `GET`／`PUT /v1/device-fit`，只影響下次 `make dev` 的推薦」／代價：契約加一端點、gateway 加一個非安全設定檔／可被「比例寫入影響判定或路由」證偽。

## 負責人 2026-12-09 原話

- 「先降上下文 跟卸載」
- 「做程序減負 在make dev開棧使用之前簡單測試適合的模型並推薦給使用者 現在可以讓使用者決定出不出境後不需要完全準確 去貼合使用者裝置的短版去開服務 不然用都沒法用」
- 「好 照這個做 評審完直接實作」
- 「顯卡預算比例放進設定頁 接受漏判(不能用就沒用)」
- 批准範圍＝本卡提案定稿版；契約差異（`contract-delta.md`）屬新增端點，依「先報再做」另待負責人批准後才改 `contracts/`。

## 已裁（記錄，不再呈裁）

- **小模型漏判**：負責人知情接受。知情內容：使用者只能對被擋下的訊息決定處置，判成 `SAFE` 的會自動出境；`qwen3:1.7b` 在既有評估集部分跑中把 ZH28（合成員工獎金內容，期望 `HIGH_RISK`）判 `SAFE`、路由 `CLOUD`，踩到門禁零容忍指標 `original_sensitive_safe == 0`（`ops/gate_eval.py:113`）。門禁 `make gate-eval` 仍以 `config.py` 預設 `qwen3:4b` 執行，不因本卡放寬。
- **推薦模型同時是高危訊息的本機回答模型**（雲端目標高危改本機回答時用分類模型，`egress.py:118-122`）：推薦 1.7b 時本機回答品質一併下降，同屬「不能用就沒用」的取捨，於起棧推薦訊息明示。

## 未決呈裁

1. **本機回答是否設生成上限**：負責人先前裁「本地回答不設 num_predict」（記憶檔 local-answer-no-num-predict）。8192 下長思考可能溢出而答非所問（探針：2048 時題目被擠出，回答偏題，`done_reason` 仍為 `stop`）。我傾向維持不設上限、只做溢出偵測與提示（決策 3）；另一選項是設 `num_predict＝num_ctx−prompt−256`，溢出前以 `length` 停止並提示「回答被截斷」，答案不偏題但會被切斷。不阻塞。
2. **契約差異**（`contract-delta.md`）：新增 `/v1/device-fit`。阻塞決策 5 的實作；其餘決策可先做。

## Why

負責人回報開服務後電腦明顯卡頓。實測：`qwen3:4b` 以 `num_ctx=16384` 常駐佔 4.75 GiB VRAM，8 GB 筆電顯卡當時已用 6.5 GB；系統 RAM 尚餘約 12.9 GB、閒置 CPU 不到半核，瓶頸在 VRAM。

## What Changes

- `services/gateway`：分類／偵測 `num_ctx` 常數 8192、截斷線推導、塊長 1500；`keep_alive` `"10m"`；本機回答上下文選擇與溢出提示；新增 `/v1/device-fit` 與 `device_fit_setting.py`（待契約批准）。
- `ops/dev.py`＋新檔 `ops/device_fit.py`：裝置適配、單一設定物件、`OLLAMA_CONTEXT_LENGTH` 8192、預載 `"10m"`／8192。
- `apps/web`：設定頁「本機模型」區（待契約批准）。
- 文件：`docs/workflow.md:63`、`README.md` 起棧段。

## Capabilities

### New Capabilities

- `device-fit-setting`：顯卡預算比例的端點與設定頁。

### Modified Capabilities

- `risk-classification`：MODIFIED「超長輸入不得繞過判定」（上下文與塊長的可證上界）；ADDED「分類模型閒置卸載」「本機回答的上下文長度」。
- `dev-fullstack`：ADDED「起棧順序與單一分類模型設定」「候選模型量測與推薦」「預算比例與量測快取」。

## Impact

- 程式：`services/gateway/src/hybrid_gateway/{ollama_client.py,risk.py,app.py}`＋新檔 `device_fit_setting.py`；`ops/dev.py`＋新檔 `ops/device_fit.py`；`apps/web/src/{SettingsPage.tsx,api.ts}`。
- 契約：新增 `/v1/device-fit`（v0.10.0，待批）；訊息上限 11000、判定輸入上限 12000 不變。
- 評估集：門檻與資料不改；`gate_eval.py:56` 單塊延遲案例現切 3 塊（有意不改）。
