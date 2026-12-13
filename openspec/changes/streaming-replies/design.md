# Design：串流回覆與停止生成 v0.2.2

## Context

動機見 proposal.md「Why」。行號錨以 `079c30f`（`origin/dev`，PR #60 合入後）為準。

- **判定先於出境**：`/v1/chat` 依序 `classify`（內含遮罩，`services/gateway/src/hybrid_gateway/risk.py:97`「masked, mapping = mask(text, spans, reserved=reserved)」）→ 覆寫 → 指示附帶 → `dispatch`；會話入口依序 `store.reserve` → `prepare_context` → `attachment_for` → `store.start` → `dispatch`（`api/conversations.py:126`「@router.post("/{conversation_id}/chat", response_model=ConversationChatResponse)」起）。雲端第一個位元組只在 `egress.py:137`「reply = await call_provider(」送出，送出內容在 `egress.py:135`「message = decision.masked if result.level == "SENSITIVE" else original」已定。**串流只改回程，不改判定。**
- **還原**：占位符 `rules.py:82`「placeholder = f"〔遮罩_{counter}〕"」；一次性還原 `rules.py:93`「return re.sub(r"〔遮罩_[0-9]+〕", lambda m: mapping.get(m.group(), m.group()), text)」；雲端 `egress.py:151`「answer = restore(reply.text, mapping)」，本地只還原指示 `egress.py:123`「answer, thinking = restore(local.text, instructions.mapping), local.thinking」。
- **全文驗證**（都要等全文到齊）：OpenAI `providers.py:125`「result.status != "completed"」與 `:128`「or api_key.get_secret_value() in text」；Anthropic `:560`「if not isinstance(text, str) or not text.strip() or api_key.get_secret_value() in text:」與 `:566`「if result.stop_reason != "end_turn" or not result.content:」；Gemini `:608`「candidate.finish_reason != types.FinishReason.STOP」；本地溢出提示事後附加 `ollama_client.py:140`「text = text + "\n\n" + OVERFLOW_NOTICE」。
- **不串流的明文**：`providers.py:115`「stream=False,」（另 `:179`、`:221`、`:553`）；`ollama_client.py:130`「"stream": False,」；規格 `openspec/specs/additional-cloud-providers/spec.md:47`「所有轉接器 SHALL 固定目的地、上限 60 秒且不串流」、`openspec/specs/cloud-providers/spec.md:11`「Responses請求MUST store=false、stream=false」。
- **架構守衛**：`tests/test_architecture.py:174`「ADAPTERS = {"call_provider", "list_provider_models", "probe_provider_capabilities"}」——呼叫轉接器的函式第一句必須取供應商控制快照；只有 `egress.py` 可匯入 `providers`。
- **會話狀態與租約**：`history.py:474`「turn.status = "unknown" if code == "REQUEST_OUTCOME_UNKNOWN" else "failed"」；本地長回答 `history.py:427`「async def run_with_lease(self, cid, token, operation):」每 `LEASE_RENEW_INTERVAL = 60` 秒續租。
- **斷線**：gateway 全倉無 `is_disconnected`／`http.disconnect` 處理；web 全目錄無 `AbortController`（Explore 盤點 grep 零命中）。
- **Gemini 回應鉤子**：`providers.py:335`「is_chat = response.request.method == "POST" and path.endswith(":generateContent")」，對整段本體逐欄驗列舉（`:359`「_validate_enum_fields(raw_page, types.GenerateContentResponse)」），需先 `aread()` 全文。
- **契約**：`contracts/openapi.yaml:39`「version: 0.10.0」；全檔無 `text/event-stream`；`ops/tests/test_contract_schema.py:619`「assert DOC["info"]["version"] == "0.10.0"」。

### 探針實錄（提案前，記錄倉外行為）

**P1 斷線處置**（真 uvicorn）。指令：`cd services/gateway && uv run python ../../probes/streaming_disconnect_probe.py`。原樣輸出（亦存 `probes/results/2026-12-13-streaming-disconnect-probe.txt`）：

```
[探針] 版本: {'starlette': '1.7.0', 'fastapi': '0.142.2', 'uvicorn': '0.54.0', 'httpx': '0.28.1'}
[探針] /inline: 用戶端讀到 3 則後關閉連線，耗時 0.08s
[探針] /producer: 用戶端讀到 3 則後關閉連線，耗時 0.06s
[探針] 斷線一秒後伺服器端狀態: {'inline': '中斷：CancelledError 已送=3', 'inline_finally_await': '失敗：CancelledError', 'producer_body_finally': '執行', 'producer': '停止 已生成=4 保存=完成'}
```

讀法：生成寫在回應產生器裡時，斷線使產生器收到 `CancelledError`，**連 `finally` 裡模擬保存的 `await` 也被取消**——輪次會停在 started，直到租約過期成 unknown。生成放在獨立工作、回應產生器只讀佇列時，產生器的 `finally` 照常執行並發停止訊號，生成工作自行停下並完成保存。D5 據此定型。

**P2 SDK 串流解析**（合成本體、MockTransport，不連外）。指令：`cd services/gateway && uv run python ../../probes/streaming_sdk_probe.py`。原樣輸出（亦存 `probes/results/2026-12-13-streaming-sdk-probe.txt`）：

```
[探針] 版本: {'openai': '3.24.0', 'anthropic': '1.11.0', 'google-genai': '2.28.0', 'httpx': '0.28.1', 'httpx2': '2.13.1'}
[探針] openai 請求: [{'method': 'POST', 'path': '/v1/responses', 'query': '', 'stream': True}]
[探針] openai 事件: ['response.created', 'response.output_text.delta', 'response.output_text.delta', 'response.completed']
[探針] openai 片段: ['你好〔遮', '罩_1〕。'] 完成物件 status= completed output_text= 你好〔遮罩_1〕。
[探針] anthropic 請求: [{'method': 'POST', 'path': '/v1/messages', 'query': '', 'stream': True}]
[探針] anthropic 片段: ['你好〔遮', '罩_1〕。'] 完成物件 stop_reason= end_turn 區塊= ['text']
[探針] gemini 請求: [{'method': 'POST', 'path': '/v1beta/models/gemini-synthetic:streamGenerateContent', 'query': 'alt=sse', 'stream': None}]
[探針] gemini 片段與結束原因: [('你好〔遮', 'None'), ('罩_1〕。', 'FinishReason.STOP')]
```

讀法：三家 SDK 在本倉鎖定版本都能逐段給文字，**並在結束時給完整物件**（OpenAI `response.completed` 的 `response`、Anthropic `get_final_message()`、Gemini 末段 `finish_reason`），所以現行全文驗證可以原樣套在完成物件上（D4）。占位符被切在兩段之間（`〔遮`｜`罩_1〕`）時 SDK 照樣分段交出，gateway 必須自己扣住（D3）。Gemini 串流打的是 `:streamGenerateContent?alt=sse`，現行鉤子不會套用（Context 末條）。限制：本體是依官方文件格式**合成**的，不證實真供應商實際送出的事件（proposal 未決 1）。

**P3 開發代理**（`make dev` 用的 Vite 代理，原樣 `apps/web/vite.config.ts`）。指令：`cd services/gateway && uv run python ../../probes/streaming_vite_proxy_probe.py`（需 `apps/web/node_modules`）。連跑兩次輸出相同，原樣（亦存 `probes/results/2026-12-13-streaming-vite-proxy-probe.txt`）：

```
[探針] 經 Vite 代理 status: 200 content-type: text/event-stream; charset=utf-8
[探針] 前五則抵達秒數（後端每 0.1 秒一則；逐段轉送應約 0.1、0.2…）: [0.12, 0.22, 0.32, 0.42, 0.52]
[探針] 用戶端中斷一秒後後端狀態: {'後端生產者': '收到停止 已生成=6'}
```

讀法：Vite 代理逐段轉送 SSE、不整段緩衝；用戶端中斷連線時代理會關掉上游連線，後端收到停止。所以「停止＝中斷連線」在開發棧可行（D5）。

**P4 省略 `stopped` 鍵**（v0.2 新增，回應兩通道次要項）。指令：`cd services/gateway && uv run python ../../probes/streaming_stopped_field_probe.py`。原樣輸出（亦存 `probes/results/2026-12-13-streaming-stopped-field-probe.txt`）：

```
[探針] 版本: {'pydantic': '2.13.5', 'fastapi': '0.142.2'}
[探針] model_dump 未停止: {'answer': None, 'thinking': None}
[探針] model_dump_json 已停止: {"answer":"","thinking":null,"stopped":true}
[探針] FastAPI 回應 未停止: {'answer': None, 'thinking': None} 已停止: {'answer': 'x', 'thinking': None, 'stopped': True}
[探針] 讀回舊資料（無鍵）: None
```

### 對標（知識時點 2026-06，據公開文件與產品行為，本卡未另存取網頁）

- **OpenAI Responses API**：`stream: true` 以 SSE 送 `response.output_text.delta`，以 `response.completed` 結束並附完整 response。**Anthropic Messages API**：`message_start`…`content_block_delta`（`text_delta`）…`message_delta`（`stop_reason`）…`message_stop`。**Gemini API**：`streamGenerateContent?alt=sse`，每段是一個 `GenerateContentResponse`，末段帶 `finishReason`。三家都是「逐段文字＋結尾完整狀態」——D4 的「逐段送、結尾全驗」對齊這個形狀。
- **ChatGPT／Claude／Gemini 網頁版**：逐字顯示；生成中送出鈕變停止鈕；停止後保留已生成的部分並可續問。**Open WebUI**：同上，停止後的回答照常進入後續上下文。**LibreChat**：停止後保留部分回答。D6、D7 取「保留已釋出部分、標示已停止」。
- **NeMo Guardrails 串流輸出防護**：以固定大小的區塊緩衝、每塊過輸出防護後才釋出（`chunk_size`／`context_size`），另有「先串流再防護」的選項。**LLM Guard**：輸出掃描器以全文為輸入，串流需呼叫端自行切塊。裁剪：本卡的輸出檢查只有「不含完整金鑰」與「占位符完整」兩項，兩者都能以**最短必要尾段**精確扣住（D3），不必採 NeMo 的固定區塊（固定區塊延遲較高，也不比精確扣住更嚴）；其餘全文性質（完成狀態、區塊型別）本質上只能在結尾判，取 NeMo「先串流、結尾判定失敗則收回」的形狀。
- **Presidio**：只做偵測與匿名化，無串流還原的現成做法；占位符跨段還原為本卡自訂（D3）。

## Goals / Non-Goals

Goals：雲端與本地回答逐段顯示；生成中可停止，停止後上游不再讀、已釋出部分保存；判定、遮罩、出境內容與次數完全不變；已送出的片段串接後永不含完整金鑰，對照表內的占位符不被切開、逐段還原等於整段還原；日誌不含任何回答內容。

Non-Goals：不改既有 JSON 端點；不逐段送思考過程（proposal 未決 3）；不做 Gemini 逐段驗證（未決 2）；不做「停止後續寫」；不新增停止端點；不改 60 秒雲端上限與不重試規則；不改上下文投影規則（停止的輪次照一般已完成輪次進入後續上下文，仍逐則重新判定）。

## Decisions

### D1 傳輸：新增兩個串流端點，200 之前完成一切判定

- `POST /v1/chat/stream`：請求本體同 `ChatRequest`；`POST /v1/conversations/{id}/chat/stream`：同 `ConversationChat`。回 200 `text/event-stream; charset=utf-8`，`Cache-Control: no-store`。
- 回 200 之前完成：來源與媒體型別守衛、本體驗證、（會話）`store.reserve`、判定、覆寫、遮罩、指示附帶、（會話）`store.start`、覆寫稽核。這段的錯誤**照既有 JSON 端點的狀態碼與 `ErrorBody` 回**（`/v1/chat/stream` 照 `/v1/chat`：403／409／422／503；會話串流照會話入口：403／404／409／413／415／503），前端沿用同一套錯誤文案。
- **前置流程共用**（架構 M3）：實作輪把兩個 JSON 處理函式中「判定→覆寫→標記→指示附帶（含 `will_answer`）→覆寫稽核」整段抽成兩個函式——`app.py` 的 `prepare_chat(state, body)` 與 `api/conversations.py` 的 `prepare_turn(state, store, conversation_id, body)`，JSON 端點與串流端點都只呼叫它們，不各寫一份。
- 出境前置檢查也在 200 之前：`egress.prepare_stream`（D4）取供應商控制快照、取金鑰、定路由與送出內容，`PROVIDER_DISABLED`、`PROVIDER_CONTROLS_UNAVAILABLE`、`KEY_NOT_CONFIGURED`、`VAULT_UNAVAILABLE` 因此與 `/v1/chat` 一樣以 409／503 JSON 回（契約 `/v1/chat` description「先於路由拒絕」原樣成立）。
- 200 之後只剩 `egress.run_stream`（D4）與保存；這段的錯誤一律以 `error` 事件送（D2）：`PROVIDER_ERROR`（JSON 端點的 502）、`REQUEST_OUTCOME_UNKNOWN`／`HISTORY_UNAVAILABLE`（會話保存或期限），以及前置檢查與上游呼叫之間供應商被停用的競態（`PROVIDER_DISABLED`／`PROVIDER_CONTROLS_UNAVAILABLE`）。
- 會話前置檢查失敗（`prepare_stream` 拋 `DispatchFailure`）：照 JSON 端點（`api/conversations.py:205`「except DispatchFailure as error:」）先 `audit_refusal`、再 `store.fail(...)`，回同狀態碼 JSON。
- 會話冪等：同 `request_id` 已完成的輪次（`work.token is None`）回 200 串流，只含一個 `done`（無 `delta`），內容同 JSON 端點的重送回應。
- 守衛：`OriginGuard` 已涵蓋 `/v1/*`（`api_guard.py:30`「if scope["type"] == "http" and scope["path"].startswith("/v1/"):」）；會話守衛以 `/v1/conversations` 前綴判斷（`api/conversations.py:43`）已涵蓋；非 JSON 本體的結局照各自的 JSON 端點：會話串流由會話守衛回 415 `UNSUPPORTED_MEDIA_TYPE`（`api/conversations.py:56` 起的媒體型別判斷），`/v1/chat/stream` 與 `/v1/chat` 一樣不加 415 守衛、由框架回 422（契約 `/v1/chat` 本無 415）；兩者雲端皆 0 次。
- 不採「同一路徑以 `Accept` 協商」：既有端點的契約、測試與回應模型零改動，回退只要前端換回舊路徑。不採 WebSocket：單向推送即可，SSE 走同一套 HTTP 守衛與代理（探針 P3）。
- 屬取捨（兩條新路徑而非協商），理由如上。

**證偽欄**：可證偽。`test_stream_endpoints_classifier_fault_zero_egress`（參數化：兩端點 × 判定器逾時／例外／輸出無法解析 × 雲端目標）：雲端串流轉接器與非串流轉接器呼叫數皆 0，回應為 200 串流、以一個 `done` 結束（`route` 為 `LOCAL` 或 `BLOCK`；`LOCAL` 時 `done` 前可有本地 `delta`，`BLOCK` 時沒有）。高危處置分別設為 `LOCAL`、`BLOCK` 各跑一次，兩個分支都有守門。`test_stream_pre_dispatch_errors_are_json`：外來 Origin 回 403 JSON、缺本體 422 JSON、不存在的會話 404 JSON、會話串流 `text/plain` 415 JSON、`/v1/chat/stream` `text/plain` 422 JSON，皆非 `text/event-stream`、雲端 0 次。`test_stream_and_json_preflow_equivalent`（架構 M3）：同一請求本體分別打 JSON 端點與串流端點（判定器樁、覆寫、標記、指示各組合），轉接器樁收到的 `message`／`system`／`model` 與覆寫稽核行相同。既有 `ops/tests/test_contract_schema.py` 對 `/v1/chat`、`/v1/conversations/{id}/chat` 的斷言不改且全綠。

### D2 事件格式：三種事件，恰好一個終止事件

```
event: delta
data: {"text":"…"}

event: done
data: <ChatResponse>（/v1/chat/stream）或 <ConversationChatResponse>（會話）

event: error
data: {"code":"PROVIDER_ERROR"}
```

- `data` 一律單行 JSON（換行經 JSON 跳脫），不用 `id:`／`retry:`。
- 每條串流**恰好一個終止事件**（`done` 或 `error`），終止事件之後關閉；`delta` 只出現在終止事件之前、且只在 `route ∈ {CLOUD, CLOUD_MASKED, LOCAL}` 時出現；`route=BLOCK` 只有 `done`。
- **`done` 是權威結果**，且有 `delta` 時 `done` 的 `answer`（會話為 `turn.result.answer`）MUST 等於所有 `delta.text` 依序串接（D3 的不變量）。例外只有兩種且無 `delta`：會話冪等重送（只送已保存的 `done`）、緩衝前即結束的 `BLOCK`。停止時沒有 `done`（用戶端已離開），保存值見 D6。前端以 `done` 取代草稿。
- `error.code` 沿用 `ErrorBody.code` 列舉，只新增 `LOCAL_UNAVAILABLE` 一個（本地中途失敗，D4）；`error` 只含 `code`，不轉傳上游訊息。
- 不送心跳：200 之前的判定階段不開串流；200 之後雲端有 60 秒上限；本地思考階段可能長時間無 `delta`——瀏覽器 `fetch` 無閒置逾時，Vite 代理不斷線（探針 P3 未測長閒置，列 tasks 4.2 真棧實錄）。

**證偽欄**：可證偽。`test_stream_event_grammar`（參數化：CLOUD、CLOUD_MASKED、LOCAL、BLOCK、`error` 五種結局 × 兩端點）：以逐行解析器斷言事件序列符合 `delta* (done|error)`、`done` 之後無位元組、每個 `data` 是單行 JSON、`done` 能以 `ChatResponse`／`ConversationChatResponse` 模型驗證、`delta` 串接等於 `done` 的答案、BLOCK 無 `delta`。

### D3 釋出緩衝：扣住可能是占位符或金鑰開頭的最短尾段

- 每個請求一個 `ReleaseBuffer(mapping, secret)`：`secret` 為雲端該家金鑰（本地為 `None`），`mapping` 為 `dispatch` 現行同一份對照（雲端＝訊息＋指示，本地＝只有指示）。
- 收到上游一段原始文字 `c`：`pending += c`；若 `secret` 在 `pending` 或「已釋出原文＋`pending`」中出現 ⇒ 立即判失敗（D4 的 PROVIDER_ERROR），不再釋出。否則算出要扣住的尾段長 `h = max(h_ph, h_key)`：
  - `h_ph`＝`pending` 最長的、能匹配 `〔(遮(罩(_[0-9]*)?)?)?$` 的後綴長度（未閉合占位符的任何開頭；數字不設上限）；
  - `h_key`＝`pending` 最長的、同時是 `secret` 真前綴的後綴長度（`secret` 為 `None` 時 0）。
  - 釋出 `r = pending[:len-h]`，`pending = pending[len-h:]`；`r` 非空時送 `delta{text: restore(r, mapping)}`，並把 `r` 累加到「已釋出原文」。
- **正確性**：每次切點都不落在占位符內部（扣住了任何未閉合開頭），所以分段還原等於整段還原：`Σ restore(rᵢ) == restore(Σ rᵢ)`。已釋出原文若含 `secret` 的某次出現的開頭，該次出現的其餘部分當時必在 `pending` 尾端而被扣住；之後若補齊即在下一段判失敗——**任一時刻已送出的串接都不含完整金鑰**。注意：模型回答若只含金鑰的前幾個字元而後續不同，那幾個字元會被釋出——現行全文檢查也只擋「含完整金鑰」，本卡不弱於現行。
- **結尾**：上游結束後，以 SDK 完成物件跑**現行同一套**全文驗證（D4）；另加一致性檢查：完成物件的全文 MUST 等於「已釋出原文＋`pending`」，否則 PROVIDER_ERROR（防止顯示的與驗證的不是同一段）。通過才釋出剩餘 `pending` 並送 `done`。
- 失敗即 `error`：已送出的 `delta` 無法撤回，前端收到 `error` 時丟棄草稿、顯示錯誤（D7），會話輪次記 failed（與 JSON 端點同碼）。這是本卡的主要代價：截斷、拒答、結尾區塊不合法的回答，使用者會先看到一段後被收回。不採「全文驗完才放」：那就等於不串流。
- 不採 NeMo 式固定區塊緩衝（見對標）。

**證偽欄**：可證偽。`test_release_buffer_properties`（切段窮舉：全文切成 1～3 段的所有切點，外加固定種子 500 組隨機多段切法；原文含 0～3 個占位符、可含金鑰全文或任意前綴、切點任意）：①每次釋出後已送串接不含 `secret`；②無論切點，`Σ delta == restore(全文)`（全文不含金鑰時）；③每個 `delta` 的原文切點都不落在任何完整占位符內部（以切點位置對全文的占位符區間逐一比對）；④全文含金鑰時結局必為 `error`，且 `error` 之前已送串接不含金鑰。`test_stream_consistency_mismatch_is_error`：轉接器樁的完成物件全文與逐段串接不同 ⇒ `error` PROVIDER_ERROR、會話輪次 failed。

### D4 轉接器與 `dispatch_stream`：同一路由、同一驗證

- 拆兩段：`egress.prepare_stream(decision, original, target, *, vault=None, controls, instructions=NOT_SET) -> StreamPlan`（200 之前，第一句 `snapshot = require_enabled(controls, target.provider)`，取金鑰、定路由與送出內容，把**這份快照的 `web_search`** 存進 `StreamPlan`；`StreamPlan` 只存在該請求記憶體，不入日誌、不持久化）與 `egress.run_stream(plan, target, client, *, controls, sink, stop) -> ChatResponse`（200 之後，`target` 為明文參數且與 `plan` 同一物件；第一句同樣 `snapshot = require_enabled(controls, target.provider)`——與前置檢查之間若被停用即 `error`；轉接器呼叫的第一個參數寫 `target.provider`）。**第二份快照只用來判啟停**：連網搜尋值與 Anthropic 是否緩衝一律取 `plan` 裡第一份快照的值（同 provider-controls「同一請求的啟停與搜尋值出自同一份快照」的口徑，以第一份為準；架構 M2）。路由分支、`answers_locally`、`message`／`system`／`mapping` 選擇與 `dispatch` **共用同一個私有函式**（實作輪把 `dispatch` 的路由前半抽出，三者都呼叫），防止口徑漂移；**金鑰取用不進該私有函式**，留在 `dispatch` 與 `prepare_stream` 各自第一句取快照之後（實作輪回改：守衛要求「呼叫 `get_secret` 的函式第一句取快照」，若把 `get_secret` 放進私有函式，該函式就得再取一次快照，違反「同一請求一份快照」）。下文「`dispatch_stream`」統稱這兩段。
- 雲端：`providers.stream_provider(provider, model, message, secret, *, web_search, reasoning_effort, system, on_text)`：
  - **OpenAI**：`responses.create(stream=True, store=False, max_output_tokens=4096, …)` 其餘參數與現行完全相同；`response.output_text.delta` 交 `on_text`；`response.completed` 的 `response` 跑現行驗證（把 `:124`～`:150` 抽成 `_openai_answer(result, api_key, searched)` 共用）。其他終止事件（`response.failed`、`response.incomplete`、`error`）或串流未見 `response.completed` 即結束 ⇒ PROVIDER_ERROR。模型清單驗證（`models.list`）照舊先做。
  - **Anthropic**：`messages.stream(...)`，`text_stream` 交 `on_text`；`get_final_message()` 跑現行驗證（抽出共用）。**搜尋開啟時走緩衝模式**：改用現行非串流呼叫（含工具定義與既有驗證），驗證通過後把全文一次交 `on_text`（實作輪回改：原稿只寫「不交 `on_text`」，與 D2「有 `delta` 時 `done.answer` 等於 `delta` 串接」須一致，故同 Gemini 一次交出）。理由：現行規則只取「最後一個搜尋區塊之後」的文字（`anthropic-text-extraction`），逐段時無法預知後面還有沒有搜尋區塊。
  - **Gemini**：本卡一律緩衝模式——非串流呼叫照舊（含現行鉤子的逐欄列舉驗證），驗證通過後把全文一次交 `on_text`（proposal 未決 2）。
  - 工具 HTTP 400 單次降級（`providers.py:247`「async def _with_tool_fallback(send, web_search):」）：400 在任何 `delta` 之前就回，照舊；降級後的第二次呼叫若已有 `delta` 送出則不可能發生（400 不帶文字）。實作輪以測試釘住「降級只在零 `delta` 時發生」。
  - 60 秒上限（`CHAT_TIMEOUT`）涵蓋整個串流；不重試；SDK logger 照舊關閉。
- 本地：`OllamaClient.answer_stream(message, model, system, on_text)`：`/api/chat` 改 `"stream": true`，其餘參數同 `answer`；逐行 NDJSON，`message.content` 交 `on_text`，`message.thinking` 累積後於結尾 `clip_thinking`；`done:true` 行的 `prompt_eval_count`／`eval_count` 判溢出，溢出時把 `"\n\n" + OVERFLOW_NOTICE` 當最後一段交 `on_text`（維持 D2 串接不變量）。本地只扣占位符（`secret=None`）。
- 架構守衛（架構 M1）：`ADAPTERS` 加 `stream_provider`；守衛範圍由「呼叫轉接器的函式」擴為「呼叫轉接器**或 `get_secret`** 的函式」，所以不呼叫轉接器、但取金鑰的 `prepare_stream` 也必須第一句取快照、`controls` 為必填關鍵字參數、函式內只取一次快照、`get_secret` 第一個參數為 `target.provider`。既有 `dispatch`、`provider_metadata`、`probe_capabilities` 已符合（三者皆先取快照再取金鑰）。
- **本地中途失敗**（架構 M4）：Ollama 在任何 `delta` 之前失敗 ⇒ 照 `dispatch`（`egress.py:125`～`:127`）`route=BLOCK`、`reason_code=LOCAL_UNAVAILABLE`，以 `done` 結束（無 `delta`，事件文法成立）；已送出至少一個 `delta` 後失敗 ⇒ `error` `LOCAL_UNAVAILABLE`（`ErrorBody.code` 與 `ConversationTurn.error_code` 列舉各加此值，`contract-delta.md` 第 6 項），會話輪次記 `failed`、不保存回答，前端丟棄草稿並顯示「本機模型中途沒有回應」。不採「當作停止保存半截」：`stopped` 的語意是使用者主動停止，混用會讓使用者以為是自己停的。
- 屬取捨（Gemini、Anthropic 搜尋走緩衝），理由：兩者的現行驗證依賴全文，逐段等價驗證需另做探針與設計；緩衝模式仍提供停止鈕，且不弱於現行。

**證偽欄**：可證偽。`test_dispatch_stream_matches_dispatch`（參數化：SAFE／SENSITIVE／HIGH_RISK × 雲端／本地 × 有無指示；限「未中途失敗」的結局）：同一 `Decision` 下 `dispatch_stream` 送給轉接器樁的 `message`、`system`、`model` 與 `dispatch` 完全相同，`done` 的 `ChatResponse` 與 `dispatch` 回傳相等。`test_openai_stream_terminal_events`（MockTransport 合成本體，格式同探針 P2）：`response.completed` 正例、`response.incomplete`／`response.failed`／缺終止事件／含金鑰 ⇒ PROVIDER_ERROR。`test_anthropic_search_is_buffered`：搜尋開啟時 `on_text` 只在 `get_final_message()` 之後被呼叫一次。`test_gemini_is_buffered`：`on_text` 只被呼叫一次且在鉤子驗證之後。`test_ollama_stream_overflow_notice`：NDJSON 合成本體超過 `num_ctx` ⇒ 最後一段是溢出提示、`done.answer` 以其結尾。架構測試變異實錄：暫存複本把 `run_stream` 第一句移走 ⇒ 紅。`test_stream_precheck_errors_are_json`：供應商停用、金鑰未設、金鑰庫故障三案經兩個串流端點皆回與 JSON 端點相同的狀態碼與 JSON、雲端 0 次；`test_disabled_between_precheck_and_run`：前置檢查後、上游呼叫前停用該家 ⇒ `error` `PROVIDER_DISABLED`、雲端 0 次。`test_search_toggle_between_snapshots`：前置檢查時搜尋關、之後打開 ⇒ 上游請求不帶搜尋工具、Anthropic 照逐段模式且不因此判失敗；反向（開→關）⇒ 帶工具、Anthropic 緩衝。`test_local_midstream_failure`：Ollama 樁送 2 段後斷線 ⇒ `error` `LOCAL_UNAVAILABLE`、輪次 `failed`；第 0 段即斷 ⇒ `done` `route=BLOCK`、`reason_code=LOCAL_UNAVAILABLE`、無 `delta`。架構守衛變異實錄另加：`prepare_stream` 把 `get_secret` 移到取快照之前 ⇒ 紅；`run_stream` 第一句改寫成 `plan.target.provider` ⇒ 紅；任一函式給 `controls` 加預設值 `None` ⇒ 紅（守衛 `controls-required`，漏傳 `controls` 必在呼叫時拋 `TypeError`，不會默默放行）。

### D5 停止：中斷連線即停止；生成跑在獨立工作

- 每個串流請求起一個**生成工作**（`asyncio.create_task`）：跑 `dispatch_stream`，把事件放進佇列，結束後自行保存（會話）或記日誌（`/v1/chat/stream`），最後放入終止事件。HTTP 回應產生器只從佇列取事件寫出，`finally` 設停止訊號（探針 P1、P3）。
- 生成工作收到停止訊號：取消「正在等上游下一段」的內層工作（上游 HTTP 連線隨之關閉；本地即 Ollama 連線關閉），**不再釋出 `pending`**，以「已釋出原文」組停止結果（D6）並保存。生成工作本身不被 HTTP 層取消，所以保存的 `await` 不會被打斷（探針 P1 的反例）。
- 期限：雲端沿用會話入口 240 秒總期限（生成工作以 `asyncio.timeout_at` 承接剩餘時間）與轉接器 60 秒；本地照舊 `run_with_lease`（取消時 `generation.cancel()`，`history.py:427` 起）。逾時結局同 JSON 端點：240 秒 ⇒ `REQUEST_OUTCOME_UNKNOWN`。
- 程序結束（非斷線）時生成工作被取消 ⇒ 輪次照現行由租約過期轉 unknown，不另處理。
- 生成工作以 `app.state` 上的集合持有強參照（避免被回收），結束即移除；lifespan 結束時取消全部。
- 不新增停止端點：中斷連線是瀏覽器唯一可靠的停止方式（關分頁、切換會話也是中斷），停止端點只會多一條要守的路徑。屬取捨。

**證偽欄**：可證偽。`test_disconnect_stops_upstream_and_saves`（真 uvicorn＋httpx 用戶端，同探針 P1 的作法；轉接器樁每 50 毫秒一段、共 100 段）：讀到 3 個 `delta` 後關閉連線，1 秒內斷言：上游樁收到取消且產出段數 < 10、會話最後一輪 `status=completed`、`result.stopped=true`、`answer` 等於用戶端已收 `delta` 的串接或其延伸（不超過伺服器已釋出的部分）。`test_disconnect_during_local_answer`：同上，本地路徑，Ollama 樁的連線被關閉。`test_no_inline_generation`（架構）：兩個串流端點的 `StreamingResponse` 產生器內不得出現 `run_stream` 呼叫（只准在生成工作函式內），變異實錄：把呼叫移進產生器 ⇒ 紅。

### D6 停止的保存與契約

- 會話：停止 ⇒ `store.complete(...)`，`turn.status=completed`，`result` 為完整 `ChatResponse`：`stopped=true`、`answer=restore(已釋出原文, mapping)`（可為空字串）、`sources=[]`、`thinking=null`，其餘判定欄位同 `done` 會給的值。
- `/v1/chat/stream`：無保存；結果日誌行照記並帶 `stopped=true`（D8）。
- 契約：`ChatResponse` 加選填 `stopped: {const: true}`；不變量：有 `stopped` ⇒ `route ∈ {CLOUD, CLOUD_MASKED, LOCAL}` 且 `answer` 為字串；`stopped` 與 `sources` 非空不並存。未停止時**不帶此鍵**（舊資料與 JSON 端點零差異）。機制：`ChatResponse.stopped: Literal[True] | None = Field(default=None, exclude_if=lambda v: v is None)`——探針 P4 實錄 pydantic 2.13.5／FastAPI 0.142.2 下 `model_dump`、`model_dump_json` 與 FastAPI 回應皆省略此鍵，已停止時帶 `true`，讀回無鍵的舊資料得 `None`；不用路由層 `response_model_exclude_none`（會連 `answer: null`、`thinking: null` 一起拿掉而違約）。
- 不加輪次狀態 `stopped`：`ConversationTurn.status` 是封閉列舉，加值會讓嚴格驗證的舊用戶端拒收整個會話；且停止的輪次在上下文、匯出、搜尋上應與已完成輪次同等對待。屬取捨。
- 上游可能已生成但未釋出的文字（`pending` 與停止後的上游輸出）**丟棄**，不保存——保存的只有使用者實際看到的部分。
- 停止發生在上游任何文字之前（含仍在 `models.list`）：`answer=""`、`stopped=true`，`route` 照判定值（表示「已判可出境」，不保證已送達上游——與現行 `REQUEST_OUTCOME_UNKNOWN` 同一不確定性）。

**證偽欄**：可證偽。`test_stopped_turn_contract`：停止後 `GET /v1/conversations/{id}` 的最後一輪通過契約 schema（含新不變量）、`stopped=true`、`sources=[]`、`thinking=null`；`test_stopped_answer_excludes_pending`：上游最後一段以金鑰前綴結尾時停止 ⇒ 保存的 `answer` 不含該前綴。`ops/tests/test_contract_schema.py` 負例：`stopped=true`＋`route=BLOCK`、`stopped=true`＋`answer=null` 皆被 schema 拒（變異實錄：刪不變量 ⇒ 負例轉紅）。`test_no_stopped_key_when_not_stopped`：`/v1/chat`、會話 JSON 入口、`GET /v1/conversations/{id}`（含本卡前存的舊輪次 JSON）回應本體皆不含 `stopped` 鍵，且通過契約 schema。

### D7 前端

- `api.ts` 新增 `streamRequest(path, init, onDelta)`：`fetch` 帶 `AbortSignal`，`res.ok` 且 `content-type` 為 `text/event-stream` 時以 `ReadableStream` ＋ `TextDecoder` 逐行解析 SSE；非串流回應（200 之前的錯誤）走既有 `request()` 的錯誤處理與文案。不用 `EventSource`：它只支援 GET、不能帶本體。
- 解析器嚴格：未知事件名、非 JSON `data`、`done` 之後還有事件、串流在終止事件前結束 ⇒ 視為錯誤（文案同「生成結果未知」）。`done` 本體以既有 `parseChat`／`parseConversationReply` 驗證。
- 草稿：逐段累加 `delta.text`，以與完成回答相同的純文字元件顯示（不另開 HTML 渲染路徑），加「生成中」標示；`done` 到達以權威結果取代；`error` 到達丟棄草稿、顯示錯誤。
- 停止：生成中送出鈕維持禁用的「處理中…」，旁邊加「停止」鈕（`aria-label="停止生成"`，v0.2.2 回改），按下 `abort()`；對話頁把草稿轉為「已停止」的本機項目（`/v1/chat` 本就不保存）；會話頁中斷後重新載入會話，以伺服器保存的輪次為準——若最後一輪仍是 `pending`（保存尚未完成），顯示「正在停止…」並於 1 秒、2 秒後各再載入一次，仍未完成則顯示既有「生成結果未知」文案。
- `stopped=true` 的回答下方標示「已停止生成」。
- 錯誤碼清單（紅隊回驗 M1）：會話輪次解析以寫死清單驗 `error_code`（`apps/web/src/conversationApi.ts:23`「const codes=['ORIGIN_REJECTED',」，不認得即整筆拋錯），清單補 `LOCAL_UNAVAILABLE`；`api.ts:269` 錯誤文案表補「本機模型中途沒有回應，回答未保存」。否則存過一次本地中途失敗的會話整個載入失敗。
- `notifyReplyDone` 照現行在終止時呼叫一次；停止不發通知。
- 等待計時（chat-shortcuts）在第一個 `delta` 到達後隱藏。

**證偽欄**：可證偽。`api.test.ts`：合成 `ReadableStream` 任意切段（含切在多位元組字元中間、切在 `\n\n` 中間）⇒ 事件序列正確；`done` 後多事件、缺終止事件、非 JSON ⇒ 拋錯。`App.test.tsx`／`Conversations.test.tsx`：逐段顯示、停止鈕觸發 `abort`、`error` 丟棄草稿、`stopped` 標示、會話頁停止後重新載入次數 ≤ 3；含一輪 `status=failed`、`error_code=LOCAL_UNAVAILABLE` 的會話能正常載入並顯示文案（清單漏補時此條紅）。

### D8 日誌

- `/v1/chat/stream` 結果行沿用 `/v1/chat` 同格式（`app.py:276`「"id=%s level=%s categories=%s reason_code=%s route=%s instructions=%s",」），結尾加 `stream=true stopped=true|false`。
- 會話串流：停止時加一行 `id=%s stream=true stopped=true route=%s`（JSON 會話入口成功時本無結果行，不新增成功行）。
- `/v1/chat/stream` 在 200 之後失敗（`error` 事件）時記一行 `id=%s stream=true error=%s`（JSON 入口的失敗由例外處理器回 JSON、本無結果行；串流的失敗不經例外處理器，不記即無跡可查）。實作輪回改（v0.2.2）。
- `delta` 內容、`pending`、已釋出長度皆不入日誌；SDK logger 照舊關閉；Ollama 模組照舊不記回應。

**證偽欄**：可證偽。`test_stream_logs_have_no_content`：合成訊息與合成回答各含唯一標記字串，跑完成、停止、`error` 三種結局，`caplog.text` 不含任一標記、不含金鑰，且每行符合現行欄位白名單（`tests/test_block_review.py:475`「def test_override_audit_log_has_only_allowed_fields(stack, caplog):」的作法）加上 `stream`、`stopped` 兩欄。

### D9 規格與文件

- 新增能力 `streaming-replies`；修改 `additional-cloud-providers`「固定錯誤與文字輸出」（不串流改為「只在串流端點讀上游串流，全文驗證時點與結果不變」）、`cloud-providers`「第一階段OpenAI文字對話」（`stream=false` 限非串流端點）、`egress-routing`「遮罩後文字不得含原片段，回應必須在本機還原」（補串流逐段還原與扣住）；`web-console` ADDED 一條。`anthropic-text-extraction` 不改：搜尋開啟時走緩衝，抽取規則原樣適用。
- ADR-0006 記錄回應改為串流的取捨；`docs/main-proposal.md:55` 範圍外條目刪「串流回應」並註明本卡。

**證偽欄**：屬取捨，理由：文件口徑跟實作走；`make gate-openspec` 驗 delta 格式，`git grep -n "不串流\|stream=false\|串流回應" -- :/` 列全部引用點逐一改或登記有意不改（tasks 1.2）。

## Risks / Trade-offs

- [結尾驗證失敗時使用者先看到一段再被收回] → 前端明示「回答未通過完整性檢查，已移除」；會話輪次記 failed 不保存內容。屬 D3 主要代價。
- [真供應商事件與文件不符] → 不符即 PROVIDER_ERROR（fail-closed，不會多出境）；合入前負責人真棧實錄（未決 1）。
- [生成工作洩漏] → `app.state` 集合持有、結束移除、lifespan 結束全取消；測試斷言每個請求結束後集合為空。
- [`dispatch` 與 `dispatch_stream` 口徑漂移] → 共用路由前半（D4）＋`test_dispatch_stream_matches_dispatch`。
- [舊用戶端不認 `stopped`] → 只影響本倉以外的用戶端；本倉前端同批改。

## Migration Plan

無資料遷移：既有輪次無 `stopped` 鍵，語意不變。回滾：前端換回 JSON 端點即可，串流端點留著無害；已保存的 `stopped` 輪次在舊前端顯示為一般回答。

## Open Questions

見 proposal「未決呈裁」三項，皆不阻塞提案並已照「我傾向」寫入本稿；未決 1 阻塞合入。

## v0.2 返修對照（提案輪雙通道）

| 藥方 | 落點 |
|---|---|
| 架構 M1 `run_stream` 簽名過不了守衛、`prepare_stream` 不在守衛範圍 | D4 第 1 條（`target` 明文參數）、「架構守衛」條（擴及 `get_secret`）、證偽欄三條變異實錄 |
| 紅隊回驗 M1（淨回歸）前端錯誤碼寫死清單拒收 `LOCAL_UNAVAILABLE` | D7「錯誤碼清單」條；D7 證偽欄；tasks 2.7、3.6 |
| 架構回驗 B1（淨回歸）v0.2 簽名 `controls=None` 與守衛「必填」互斥 | D4 第 1 條兩個簽名 `controls` 無預設值（v0.2.1）；證偽欄加 `controls` 預設值變異實錄 |
| 架構 M2 兩份快照的搜尋值取哪份 | D4 第 1 條「第二份快照只用來判啟停」；證偽欄 `test_search_toggle_between_snapshots` |
| 架構 M3 前置流程重複兩份 | D1「前置流程共用」條；證偽欄 `test_stream_and_json_preflow_equivalent` |
| 架構 M4 本地中途失敗未定義 | D4「本地中途失敗」條、D2 `error.code` 條、`contract-delta.md` 第 6 項；證偽欄 `test_local_midstream_failure` |
| 架構 M5／紅隊 m2 規格「不含 `〔遮罩_`」比設計嚴 | `specs/egress-routing/spec.md`、`specs/streaming-replies/spec.md` 改為「對照表內占位符不被切開、逐段還原等於整段還原」；Goals |
| 架構 m6／紅隊 m3 未停止時省略鍵的機制 | D6 契約條（`exclude_if`，探針 P4）；`contract-delta.md`「不改」段改寫；證偽欄 `test_no_stopped_key_when_not_stopped` |
| 紅隊 m1 判定器故障 LOCAL 情境與串接不變量衝突 | D1 證偽欄、D2「`done` 是權威結果」條的例外；`specs/streaming-replies/spec.md` 判定器逾時情境 |
| 外包檢查：`text/plain` 回 415 或 422 未定 | D1 守衛條寫死（會話 415、`/v1/chat/stream` 422） |
| 外包檢查：會話前置檢查失敗是否記失敗與稽核 | D1「會話前置檢查失敗」條 |

## v0.2.2 實作輪回改（提案品質准入第 5 條：實作偏離回提案）

| 偏離 | 落點 |
|---|---|
| 金鑰取用不進共用私有函式（守衛「呼叫 `get_secret` 的函式第一句取快照」與「同一請求一份快照」並存的唯一寫法） | D4 第 1 條末句 |
| Anthropic 搜尋開啟時改用現行非串流呼叫、驗證後一次交 `on_text`（原稿只寫「不交 `on_text`」，與 D2 串接不變量不一致） | D4 Anthropic 條 |
| `/v1/chat/stream` 串流失敗加記 `stream=true error=` 一行 | D8 末條；矩陣 M-218 |
| 生成中送出鈕保留「處理中…」並在旁加「停止」鈕（`aria-label="停止生成"`），不把送出鈕本身換掉：既有「送出中不可連點」測試以送出鈕禁用為判據 | D7 停止條 |
| 轉接器層亦比對完成物件全文與逐段串接（OpenAI、Anthropic），不只靠 `ReleaseBuffer.finish` | D4 OpenAI／Anthropic 條 |
