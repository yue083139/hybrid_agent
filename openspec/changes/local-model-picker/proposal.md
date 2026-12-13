# 本地模型改為下拉清單：只列本機可用模型 v0.2

版本：v0.2（提案輪雙通道評審返修）
檔位：S（`contracts/` 新增端點與錯誤碼；選單決定本機回答可選的模型，涉出境路徑邊界）；主人：@yue083139；狀態：提案定稿 v0.2（開方 agent 回驗兩通道 CLEARED）；契約差異（`contract-delta.md`）待負責人批准。
評審閉環否：提案輪紅隊 NOT CLEARED（0B/1M/1m）、架構 NOT CLEARED（0B/1M/2m），兩通道重要項同一條，v0.2 已逐條落藥方（design「v0.2 返修對照」）；開方 agent 回驗紅隊 CLEARED、架構 CLEARED（架構回驗另抓 v0.2 新句與 workspace-sidebars 衝突一條，已於 2533d26 修並再驗 CLEARED）。測試與門禁綠否：提案期探針已跑（`probes/results/2026-12-11-ollama-local-models.txt`，原樣輸出見 design「探針實錄」）；`make gate-docs` 於提交前跑。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-210～M-212（合入 dev 後改號：M-195～M-209 已由 #53–#60 占用），皆 uncovered，守門皆「計畫新增」；不改既有行。

1. 選「新增唯讀 `GET /v1/local-models`，gateway 依 `/api/status`、`/api/tags`、`/api/show` 篩出本機可用模型回給介面；介面不直接連 Ollama」／代價：契約加一端點一錯誤碼、每次列清單多 N＋2 次本機請求（不載入模型）／可被「web 原始碼出現 `11434` 或 `/api/tags`」或「列清單時 `/api/ps` 出現新載入模型」證偽。
2. 選「清單只收四條全過者：Ollama 雲端功能停用、本機 GGUF（與 `ollama_client._call` 同一判斷式，抽成單一函式共用）、`capabilities` 含 `completion`、名稱符合契約 N13；雲端功能未停用時整份不回（503）」／代價：`hf.co/...` 帶斜線的模型要另建別名才看得到／可被「`remote_host` 非空、`embedding`-only 或帶斜線的模型出現在清單」或「雲端未停用仍回 200」證偽。
3. 選「清單只是選項來源、不是放行依據：每次送出前 `ollama_client._call` 的逐則本機檢查照舊，清單過期或被竄改都不放寬」（屬取捨，理由見 design D3）／代價：無／可被「以清單外遠端模型 ID 送出時，假 Ollama transport 收到任何 `/api/chat`」證偽（不以雲端轉接器次數判：ollama 目標本就不經轉接器，見 design D3）。
4. 選「會話頁『會話模型 ID』與臨時對話『模型 ID』由文字框改為下拉；目前值不在清單時仍列為一項並標『不在本機清單』，讀取失敗時只留目前值＋錯誤訊息＋重新載入鈕，不退回文字框」／代價：無法手打清單外的名字／可被「兩頁仍有 ollama 模型的文字輸入框」或「讀取失敗時無法看到目前值」證偽。

## 負責人 2026-12-11 原話

- 「在會話模型裡把ollama可用有下載的模型列成一個下拉清單而不是讓我用打字的」
- 「直接在這個會話開這張卡」（本卡不另開會話，負責人明示）

## Why

本地模型 ID 目前要手打（`apps/web/src/Conversations.tsx`、`App.tsx` 的 `<input pattern=…>`），打錯只會在送出時得到「本機模型不可用」；使用者也看不到本機裝了哪些模型。今天實際換用 TwIL 時，帶斜線的 `hf.co/...` 名稱還不符契約 N13，要另建別名才能用。

## 對標（知識時點：訓練知識，2026-12-11 未另查）

Open WebUI、LM Studio、Msty 皆以 Ollama `/api/tags`（或自家模型庫）列出已下載模型供下拉選擇，不要求手打；Open WebUI 另依模型能力把 embedding 模型排除在對話選單外。本卡取「下拉＋排除非對話模型」，另加本專案特有的「只列本機、非遠端」篩選。

## What Changes

- `contracts/openapi.yaml`：新增 `GET /v1/local-models`、`LocalModels`／`LocalModel` schema、`ErrorBody` 加 `LOCAL_MODELS_UNAVAILABLE`（細目見 `contract-delta.md`，待批准）。
- gateway：新端點；本機判斷式自 `ollama_client._call` 抽出共用，`_call` 行為不變。
- web：兩頁 ollama 模型改下拉、載入與失敗狀態、重新載入鈕。

## Capabilities

### New Capabilities
- `local-model-catalog`：列出本機可用的 Ollama 模型及其篩選規則。

### Modified Capabilities
- 無既有需求改寫；`web-console` 以 ADDED 新增下拉需求（`specs/web-console/spec.md`）。

## Impact

- 契約版本 0.10.0 → 0.11.0。
- 不改分類模型、判定口徑、路由與遮罩；不改 `make dev` 的推薦流程。

## 有意不改

- `ops/device_fit.py` 的 `local_gguf()` 與 gateway 判斷式各一份：ops 不依賴 gateway 套件（既有分層），本卡只合併 gateway 內的一份。
- 雲端供應商的模型下拉（`/v1/providers/{provider}/models`）不動。
