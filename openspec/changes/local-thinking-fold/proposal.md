# 本地回答思考過程分欄摺疊 v1.1

檔位：S（`contracts/` 的 `ChatResponse` 新增欄位；本地回答進會話歷史，牽涉出境上下文）；主人：@yue083139；狀態：實作完成；評審閉環：提案輪雙通道＋定點回驗 CLEARED×2，實作輪雙通道 CLEARED×2；契約差異負責人 2026-12-05 對話原話「批准契約差異」。
選了本地回答不帶 `think` 參數、讀 Ollama 的 `message.thinking` 分欄／代價是不支援思考的模型拿不到思考欄位／可被 `probes/results/ollama-thinking.txt` 證偽（三種 `think` 值的欄位落點）。
選了 `ChatResponse.thinking` 選填欄位，只在 `route=LOCAL` 時可為字串，上限 32000 字／代價是契約變更需負責人批准、超長思考在 `OllamaClient.answer` 與模型驗證前各截一次、不拋例外／可被契約測試與 `test_local_thinking.py` 證偽。
選了思考過程只存本機加密歷史、永不進會話上下文／代價是雲端後續輪次看不到本地推理／可被「下一輪雲端收到的上下文不含思考文字」測試證偽。
選了前端以預設收合的「思考過程」區塊呈現在回答上方／代價是多一次點擊才看得到推理／屬取捨，對標 Claude、ChatGPT、Gemini 的摺疊思考區段。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-087（分欄與契約）、M-088（思考不出境與前端摺疊）。

## Why

負責人 2026-12-05 原話：「把本機的回答THINKING的部分和回答的部分區別開來，可以參考CLAUDE GPT GEMINI的THINKING區段怎麼摺疊的，不然內容很難看」。需求已證實。

現況（`services/gateway/src/hybrid_gateway/ollama_client.py:108`「"think": False,」）送 `think:false`，但 qwen3:4b 仍會推理，且推理以無標記的純文字混在 `content` 開頭（探針：`think=False: thinking_chars=0 content_chars=1321`），事後無法可靠切開。不帶 `think` 時 Ollama 自行分欄（`think=None: thinking_chars=787 content_chars=131`）。

附帶效果：現況下推理文字是「回答」的一部分，會存進會話歷史並在後續雲端輪次作為助手列送出；分欄後只送正文，出境面縮小。

## What Changes

- `OllamaClient.answer` 不再帶 `think`，回傳正文與思考（無則 `None`）；分類用的 `structured` 不變（仍 `think:false`＋JSON schema）。
- `ChatResponse` 新增選填 `thinking: string | null`，`maxLength` 32000；只在 `route=LOCAL` 時可非 null。超過上限時 gateway 截斷前 32000 字。
- 會話歷史照存 `thinking`（同一加密 envelope）；`select_context` 只取 `answer`，思考永不進上下文、永不出境；日誌不記思考。
- 前端 `ChatResult` 在回答上方以 `<details>`（預設收合）顯示「思考過程」，單則對話與會話頁共用。

## Capabilities

### New Capabilities
- `local-thinking`：本地回答思考分欄、契約欄位、不出境與摺疊呈現。

### Modified Capabilities
無（`egress-routing` 的既有要求不變，本卡只新增不出境的補充要求於新能力內）。

## Impact

`ollama_client.py`、`egress.py`、`models.py`、`contracts/openapi.yaml`、`apps/web/src/{api.ts,ChatResult.tsx,App.css}`、永久測試與探針；無新依賴、無資料庫結構變更。會話 envelope 體積與現況相當（現況推理已整段存在 `answer` 內，分欄後總字數不增）。舊版讀到含 `thinking` 的輪次會因 `StrictModel` 拒收未知欄位而判 `HISTORY_CORRUPT`，回滾需先清會話資料。

與 PR #36（block-review-rules）同動 `ChatResult.tsx`、`api.ts`、`models.py`、`contracts/openapi.yaml`，後合者解衝突。
