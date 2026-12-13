# 串流回覆與停止生成 v0.2.2

版本：v0.2.1（提案輪雙通道評審返修：架構 M1～M5、m6，紅隊 m1～m3；回驗淨回歸兩條：架構 B1、紅隊 M1）
檔位：S（出境路徑的回程、遮罩還原、`contracts/` 變更、雲端與本地轉接器；需 ADR-0006）；主人：@yue083139；狀態：提案定稿（2026-12-13，提案輪回驗兩通道 CLEARED）；實作中。負責人 2026-12-13 原話「契約提案寫好後不用再等我批，直接進入實作。repo 其他規定照舊，包括只有我能推送。」——即本卡定稿版契約差異（`contract-delta.md`）已預先批准；提案輪評審仍照跑，定稿後才動 `contracts/`。
評審閉環否：提案輪紅隊 NOT CLEARED（0B/0M/3m）、架構 NOT CLEARED（0B/5M/1m），v0.2 已逐條落藥方（design「v0.2 返修對照」）；回驗架構 NOT CLEARED（1B，淨回歸）、紅隊 NOT CLEARED（1M，淨回歸），v0.2.1 已修；定點回驗架構、紅隊皆 CLEARED，提案定稿。測試與門禁綠否：提案前探針四支（design「探針實錄」，記錄倉外行為，不是驗收）；`make gate-docs` 待本批跑。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-210～M-219，皆 uncovered，守門皆「計畫新增」；不改既有行。

1. 選「新增兩個串流端點（`POST /v1/chat/stream`、`POST /v1/conversations/{id}/chat/stream`），判定、覆寫、遮罩、出境前置檢查（供應商停用、金鑰）、`store.start` 全部在回 200 之前完成，之後才開 `text/event-stream`；既有 JSON 端點一字不改」／代價：契約多兩條路徑、前端兩頁改用新端點／可被「判定器逾時時串流端點的雲端串流轉接器呼叫數不為 0」或「既有 JSON 端點的契約測試轉紅」證偽。
2. 選「逐段釋出前保留尾端：任何可能是占位符 `〔遮罩_n〕` 或金鑰開頭的尾段都先扣住，釋出段先還原再送；全文檢查（完成狀態、金鑰、區塊型別）照舊在結尾跑，不過就送 `error`、輪次記 failed、前端丟棄草稿」／代價：被截斷或結尾才判失敗的回答，使用者會先看到一段後被收回／可被「任一時刻已送出的 delta 串接後含完整金鑰或殘缺占位符」或「結尾檢查失敗時輪次被記為 completed」證偽。
3. 選「停止＝用戶端中斷連線（不新增停止端點）；生成跑在獨立工作，HTTP 回應產生器只讀佇列，斷線時發停止訊號，由生成工作取消上游並保存」／代價：前端停止後要重新載入會話才看得到保存結果／可被「斷線後輪次停在 pending／started 直到租約過期」或「斷線後上游串流仍在讀」證偽（探針 P1 已證：生成若直接寫在回應產生器裡，斷線時連保存用的 await 都被取消）。
4. 選「停止的輪次記 `completed`，`result.stopped=true`、`answer`＝已釋出且已還原的文字（可為空字串）；契約加 `ChatResponse.stopped` 一個選填欄位（未停止時省略鍵），不加輪次狀態」／代價：舊用戶端不認得 `stopped` 會把半截回答當完整回答顯示（本倉前端同批改）／可被「停止的輪次 `answer` 含未釋出的保留尾段」或「`stopped=true` 與 `route=BLOCK` 並存」證偽。
5. 選「Gemini 與 Anthropic（搜尋開啟時）先以緩衝模式上線：端點照樣是串流，但整段答案驗證完才一次送出 delta」／代價：這兩種情況沒有逐字效果，只得到停止鈕／可被「緩衝模式下 delta 早於上游結束事件送出」證偽；屬取捨，理由見 design D4。

## 負責人原話（批准範圍）

- 2026-12-13：「從串流回覆開始」（從實作清單選定本卡）。
- 2026-12-13：「串流回覆＋停止生成：契約提案寫好後不用再等我批，直接進入實作。repo 其他規定照舊，包括只有我能推送。」
- 批准範圍＝本卡提案定稿版（提案輪評審收斂後）的 `contract-delta.md` 與下方未決照「我傾向」定案。

## 未決呈裁

1. 真供應商串流格式（OpenAI Responses、Anthropic Messages、Ollama `/api/chat`）：本機無金鑰、無外網、無 Ollama，只能以 SDK 解析官方文件格式的合成本體（探針 P2）。我傾向照文件格式實作，以 SDK 的完成物件跑現行全文驗證（格式不符一律落 `error` PROVIDER_ERROR，fail-closed）；**請負責人實作合入前在本機跑 tasks 4.2 的真棧實錄**。不阻塞提案，阻塞合入。
2. Gemini 逐段：現行回應鉤子對整段本體逐欄驗證列舉值（`providers.py:359`「_validate_enum_fields(raw_page, types.GenerateContentResponse)」），串流時鉤子不能先讀完本體。我傾向本卡 Gemini 走緩衝模式（決策 5），逐段驗證另立卡。不阻塞。
3. 本地模型的思考過程：我傾向本卡只逐段送正文，思考過程照現行在 `done` 一次給（思考型模型在思考階段畫面只有計時）。逐段思考另立卡。不阻塞。

## Why

現在三家雲端與本地模型都是「整段生成完才回」：轉接器寫死 `stream=False`（`services/gateway/src/hybrid_gateway/providers.py:115`「stream=False,」、`ollama_client.py:130`「"stream": False,」），規格也明文要求不串流（`openspec/specs/additional-cloud-providers/spec.md:47`「所有轉接器 SHALL 固定目的地、上限 60 秒且不串流」）。前端只能等，等待期間沒有任何內容，也停不下來——web 全目錄沒有 `AbortController`，gateway 不處理斷線。本地長回答動輒數十秒，雲端長回答也可能接近 60 秒上限。對標的四家產品（ChatGPT、Claude、Gemini、Open WebUI）都是逐字顯示並提供停止鈕。

不串流原是 2026-10-05 的範圍取捨（`docs/decisions/owner-2026-10-05-openai-first.md:9`「4. Gemini／Anthropic、串流、多輪歷史及模型能力過濾列具名follow-up」、`docs/main-proposal.md:55`「串流回應（第 2 期視轉接器卡再議）」），三家轉接器與會話都已完成，本卡接手。

## What Changes

- gateway：新增 `streaming.py`（釋出緩衝、SSE 編碼、生成工作與停止訊號）；`egress.py` 新增 `prepare_stream`（200 之前：供應商控制、金鑰、路由）與 `run_stream`（200 之後：逐段生成），與 `dispatch` 共用同一套路由與驗證；`providers.py` 新增 `stream_provider`；`ollama_client.py` 新增 `answer_stream`；`app.py` 與 `api/conversations.py` 各把前置流程抽成共用函式並各加一個串流端點；守衛（來源、媒體型別、會話）涵蓋新路徑。
- 契約：新增兩條串流路徑、`StreamDelta` schema、`ChatResponse.stopped` 選填欄位與不變量、`LOCAL_UNAVAILABLE` 錯誤碼（`contract-delta.md`，0.10.0 → 0.11.0）。
- web：`api.ts` 新增 SSE 讀取器；對話頁與會話頁改走串流端點、逐段顯示草稿、生成中送出鈕換成「停止」；已停止的回答標示「已停止」。
- 規格：新增能力 `streaming-replies`；修改 `additional-cloud-providers`、`cloud-providers`、`egress-routing` 各一條需求的不串流與還原時點條文；`web-console` 加一條。
- ADR-0006：回應改為串流，修訂 2026-10-05 範圍取捨與 `docs/main-proposal.md` 範圍外條目。

## Capabilities

### New Capabilities

- streaming-replies：串流端點、事件格式、釋出緩衝、停止與保存、日誌。

### Modified Capabilities

- additional-cloud-providers：「固定錯誤與文字輸出」改為容許串流讀取，全文驗證時點不變。
- cloud-providers：「第一階段OpenAI文字對話」的 `stream=false` 改為僅限非串流端點。
- egress-routing：「遮罩後文字不得含原片段，回應必須在本機還原」補串流還原條文。
- web-console：ADDED 串流顯示與停止鈕。

## Impact

gateway（egress、providers、ollama_client、app、api/conversations、api_guard／api/keys 守衛路徑、新檔 streaming）、web（api、App、Conversations、ChatResult）、`contracts/openapi.yaml`、`ops/tests/test_contract_schema.py`、四份規格、ADR-0006、`docs/main-proposal.md:55`。不改資料庫 schema、不改判定口徑與遮罩規則、不改金鑰庫。

產品現在要不要：需求為負責人 2026-12-13 選定（證實）。引入成本：兩個端點、一個約 200 行的串流模組、三家轉接器各一個串流分支；判定路徑零改動，雲端呼叫次數不變（一則一次）。效益的實測數字（首字時間）需真供應商與真 Ollama，列入 tasks 4.2 由負責人跑；合成探針只能證明逐段轉送（探針 P3：經 Vite 代理每 0.1 秒一則照序抵達）。

## 驗收

M-210～M-219 見 tasks 第 2 節；兩個串流端點 × 判定器故障（逾時、例外、輸出無法解析）各一條「雲端串流轉接器 0 次」負例。
