# 本地回答思考過程分欄摺疊 v1.1

## Context

本地回答經 `egress.dispatch` 呼叫 `OllamaClient.answer`（`services/gateway/src/hybrid_gateway/egress.py:74`「answer = await client.answer(original」），單則對話與會話共用同一入口。會話上下文只取每輪的 `turn.result.answer`（`services/gateway/src/hybrid_gateway/conversation_context.py:44`「("assistant", turn.result.answer or "")」）。

對標（知識時點 2026-06）：Claude.ai、ChatGPT、Gemini 都把推理放在回答上方的可摺疊區段，預設收合，標題類似「思考過程」或「已思考 N 秒」；Open WebUI 對本機模型的 `<think>` 區段同樣渲染為可摺疊區塊。本卡沿用「預設收合、在回答上方、與正文視覺區隔」三點，不做計時（非串流回應拿不到思考時長）。

## Goals / Non-Goals

**Goals:** 本地回答的推理與正文分開呈現；推理預設收合；推理永不出境。
**Non-Goals:** 雲端供應商的推理摘要（各家 API 回傳形狀不同，另卡）；串流顯示；把簡體推理轉成繁體（模型行為，另卡）；分類器提示詞或模型變更。

## Decisions

### D1 本地回答不帶 `think`，讀 `message.thinking`
`answer` 的請求移除 `think` 欄位；回傳 `LocalAnswer(text, thinking)`，`thinking` 取 `message.thinking`，非字串或空字串一律 `None`。不帶 `think` 而不是送 `think:true`，因為不支援思考的模型收到 `think:true` 會回 400。
證偽欄：可證偽；`probes/ollama_thinking_probe.py` → `probes/results/ollama-thinking.txt`：
~~~text
version {'version': '0.40.21'}
status {'cloud': {'disabled': True, 'source': 'env'}}
capabilities qwen3:4b ['completion', 'tools', 'thinking']
think=False: thinking_chars=0 content_chars=1321
think=None: thinking_chars=787 content_chars=131
think=True: thinking_chars=2425 content_chars=26
non-thinking model think=True: 400 {"error":"\"bge-m3\" does not support thinking"}
~~~
未能實測「不支援思考的聊天模型、不帶 `think`」：本機只有 qwen3 系列與嵌入模型 bge-m3；依 Ollama 預設行為不帶參數即不觸發思考檢查，屬倉外行為假設，實作期以假 transport 測「回應無 `thinking` 欄位 ⇒ `None`」守住本卡這側。

### D2 契約：`ChatResponse.thinking` 選填，限 `route=LOCAL`
`thinking: {type: [string, "null"], maxLength: 32000}`，不列入 `required`（舊客戶端與舊會話列相容）；`allOf` 加「`route` ∈ {CLOUD, CLOUD_MASKED, BLOCK} ⇒ `thinking` 為 null」。截斷落點寫死兩層，兩層都不拋例外：①`OllamaClient.answer` 在回傳 `LocalAnswer` 前截斷保留前 32000 字（位於 `dispatch` 本地分支的 `except Exception → BLOCK` 範圍內）；②Pydantic 端 `thinking: str | None = None` 以 `field_validator(mode="before")` 再截一次，不設會拋錯的 `max_length`。路由不變量同樣不拋錯：`model_validator(mode="after")` 遇非 LOCAL 路由時把 `thinking` 正規化為 None，`dispatch` 雲端分支本來就不設思考。理由：`egress.py:107`「return ChatResponse(」在所有 try 之外，Pydantic `ValidationError` 訊息帶 `input_value`（被驗證的原值開頭），若在此拋錯會回 500 並把思考開頭寫進主控台日誌，會話路徑還會因例外不是 `DispatchFailure`／`HistoryError` 而讓該輪懸到租約到期。
證偽欄：可證偽；契約測試對「CLOUD 路由帶 thinking」與「超長 thinking」判紅；`test_local_thinking.py` 斷言 40000 字思考經 `/v1/chat` 與會話路徑皆 200、長度 32000、`caplog` 不含思考開頭，雲端路由硬塞思考時回應為 null。上限 32000 屬取捨：探針一次短問答思考約 0.8–2.5 千字，32000 字涵蓋長推理。會話 envelope 的 2 MiB 是整個會話共用（`services/gateway/src/hybrid_gateway/history.py:106`「if len(payload) > 2 * 1024 * 1024:」），最多 100 輪；長思考約 20 輪即可能撞 `HISTORY_LIMIT`。此最壞情況現況已存在（推理混在沒有長度上限的 `answer` 內），探針同題現況正文 1321 字、分欄後思考 787＋正文 131 字，總量不增，不是本卡引入的回歸。

### D3 思考只存本機、永不進上下文、永不記日誌
會話輪次的 `result.thinking` 隨既有加密 envelope 存放；`select_context` 不改，仍只取 `answer`；`dispatch` 雲端分支永遠回 `thinking=None`；請求日誌格式不變（不含答案也不含思考）。
證偽欄：可證偽；測試「本地輪次帶思考 → 下一輪雲端轉接器收到的訊息不含思考文字」與「雲端回應 thinking 為 null」；`caplog` 斷言思考文字不出現在日誌。

### D4 前端：回答上方預設收合的「思考過程」
`ChatResult` 在 `result.thinking` 為非空字串時，於回答上方渲染 `<details className="thinking"><summary>思考過程</summary><div>{thinking}</div></details>`，不帶 `open`；以文字節點渲染（不解析 HTML／Markdown）。樣式：較小字級、次要文字色、左側細線，與正文區隔。`parseChat` 驗證 `thinking` 為字串、null 或缺省，其他型別判 invalid；非 LOCAL 路由帶字串判 invalid。
證偽欄：屬取捨，理由是對標三家的共同做法；可測部分以 vitest 斷言預設收合、點擊展開、無思考時不渲染、HTML 字元不被解析。

### D5 回滾
舊版 `StrictModel`（`extra="forbid"`）拒收含 `thinking` 的會話列，且一筆不合即整個會話判 `HISTORY_CORRUPT`，影響範圍為本卡上線後有本地回答的所有會話。回滾步驟：備份並清除會話資料後退版；無資料庫結構變更。
證偽欄：屬取捨，理由是與既有卡同一回滾模式，不為一個顯示欄位做向前相容層。

## Risks / Trade-offs

- [模型不分欄仍把推理寫進正文] → 只發生在不支援思考能力的模型，維持現況呈現，不會更糟。
- [思考中含使用者敏感原文] → 思考只在 `route=LOCAL` 產生、只存本機加密歷史、不進上下文；與現況相比出境面縮小。
- [思考模式生成量大、本地回答已無時長上限且未設 `num_predict`] → 截斷只限存量不限算力；列 followup（主人 @yue083139）評估 `num_predict` 上限。
- [與 PR #36 衝突] → 同動四個檔案，後合者解衝突；兩卡語意不重疊（#36 加 `highlights`，本卡加 `thinking`）。
