# Tasks v0.2.2

## 0. 提案期（本批）

- [x] 0.1 提案前探針 P1 斷線處置、P2 SDK 串流解析、P3 Vite 代理（v0.2 加 P4 省略 `stopped` 鍵）（`probes/streaming_*_probe.py`），原樣輸出入 design「探針實錄」與 `probes/results/2026-12-13-streaming-*.txt`
- [x] 0.2 四件套＋`contract-delta.md`＋ADR-0006 v0.1；矩陣 M-210～M-219（uncovered，守門「計畫新增」）
- [x] 0.3 提案輪雙通道評審：紅隊 NOT CLEARED（0B/0M/3m）、架構 NOT CLEARED（0B/5M/1m）；v0.2 依藥方改稿（design「v0.2 返修對照」），新增探針 P4
- [x] 0.3a 開方通道回驗 v0.2：紅隊 NOT CLEARED（0B/1M/0m，淨回歸：前端錯誤碼清單）、架構 NOT CLEARED（1B/0M/0m，淨回歸：`controls=None`）；兩條皆屬「淨回歸」可阻塞類，v0.2.1 落點（design「v0.2 返修對照」末兩列）
- [x] 0.3b 兩條淨回歸由開方通道定點回驗：架構、紅隊皆 CLEARED，提案定稿（2026-12-13）

## 1. 契約與文件（先於實作）

- [x] 1.1 依 `contract-delta.md` 改 `contracts/openapi.yaml`（0.11.0，抬頭補批准註記與原話）；`ops/tests/test_contract_schema.py` 補斷言、版本斷言改 `>=`；先紅（10 failed）後綠（174 passed）；變異實錄：暫存複本刪 `stopped` 不變量 ⇒ `stopped`＋`BLOCK`＋`answer: null`、`stopped`＋非空 `sources` 兩條負例轉紅（2 failed）
- [x] 1.2 訂正落全：`git grep -n -e "不串流" -e "stream=false" -e "stream=False" -e "串流回應" -e "\"stream\": False" -- :/` 逐點改或登記有意不改（`openspec/changes/archive/`、已合入卡的 design、`docs/decisions/owner-2026-10-05-openai-first.md` 為歷史紀錄不改；非串流路徑的 `stream=False` 保留）；`docs/main-proposal.md:55` 刪「串流回應」並註明本卡；README 對話段補一句串流與停止。
  - 已改：`docs/main-proposal.md:55`、README（端點兩處＋「串流回覆與停止生成」一節）；`apps/web/src/Elapsed.tsx:3` 註解於 3.6 隨程式改。
  - 有意不改：`openspec/specs/{additional-cloud-providers,cloud-providers}/spec.md`（本卡 delta 於封存時合入）；`openspec/changes/{chat-history-persistence,chat-shortcuts,reply-notify}/`（已合入卡的歷史紀錄）；ADR-0006 兩處（描述修訂前狀態）；`ops/dev.py`、`ops/device_fit.py`、`probes/ollama_*`、`ollama_client.py:52`（分類與量測呼叫，非回答）；`providers.py:115`／`:179`／`:221`／`:553`、`ollama_client.py:130`、`probes/*_sdk_probe.py`、`probes/cloud_web_search_probe.py` 與兩支轉接器測試（非串流 JSON 端點照舊 `stream=False`，cloud-providers 規格 delta 明定）

## 2. 先寫驗收（全部先紅）

- [x] 2.1 gateway `tests/test_streaming_buffer.py`：D3 `test_release_buffer_properties`（切段窮舉＋固定種子隨機）、`test_stream_consistency_mismatch_is_error`
- [x] 2.2 gateway `tests/test_streaming_endpoints.py`：D1 `test_stream_endpoints_classifier_fault_zero_egress`、`test_stream_pre_dispatch_errors_are_json`；D2 `test_stream_event_grammar`；`test_stream_and_json_preflow_equivalent`；D4 `test_dispatch_stream_matches_dispatch`、`test_stream_precheck_errors_are_json`、`test_disabled_between_precheck_and_run`、`test_search_toggle_between_snapshots`、`test_local_midstream_failure`；D6 `test_stopped_turn_contract`、`test_stopped_answer_excludes_pending`、`test_no_stopped_key_when_not_stopped`；D8 `test_stream_logs_have_no_content`
- [x] 2.3 gateway `tests/test_streaming_adapters.py`（MockTransport 合成本體，格式同探針 P2）：D4 `test_openai_stream_terminal_events`、`test_anthropic_search_is_buffered`、`test_gemini_is_buffered`、`test_ollama_stream_overflow_notice`、工具 400 降級只在零 `delta` 時發生
- [x] 2.4 gateway `tests/test_streaming_disconnect.py`（真 uvicorn）：D5 `test_disconnect_stops_upstream_and_saves`、`test_disconnect_during_local_answer`；每個請求結束後生成工作集合為空
- [x] 2.5 gateway `tests/test_egress_failclosed.py` 增兩個串流端點的判定器故障負例（同 2.2 第一條，放在既有 fail-closed 檔以便門禁聚合）
- [x] 2.6 gateway `tests/test_architecture.py`：`ADAPTERS` 加 `stream_provider`、守衛擴及呼叫 `get_secret` 的函式、`prepare_stream`／`run_stream` 第一句取快照、`test_no_inline_generation`；各附變異實錄（含 `get_secret` 移到快照前、`plan.target.provider`）
- [x] 2.7 web：`api.test.ts`（SSE 解析器任意切段、嚴格錯誤）、`App.test.tsx` 與 `Conversations.test.tsx`（逐段顯示、停止、`error` 丟棄草稿、`stopped` 標示、停止後重新載入 ≤ 3 次、含 `LOCAL_UNAVAILABLE` 失敗輪次的會話能載入）
- [x] 2.8 跑一次確認 2.1～2.7 皆紅（原樣輸出貼 PR）——2026-12-13 實錄：gateway 98 紅＋1 收集錯誤（`hybrid_gateway.streaming` 不存在）、web 19 紅；紅因皆為端點 404、`stream_provider`／`answer_stream`／`streamRequest` 不存在。先綠者三條已收緊（`test_ollama_stream_missing_done_is_error` 改核專屬例外 `LocalStreamError`、`unknown_conversation` 核錯誤碼、會話日誌測試核終止事件）；仍先綠的三條屬中介層前置守衛（外來 Origin 403、會話 `text/plain` 415），路由前即生效，保留作回歸守衛。`test_disconnect_during_local_answer` 併入 `test_disconnect_stops_upstream_and_saves[local]`

## 3. 實作

- [x] 3.1 `streaming.py`：`ReleaseBuffer`、SSE 編碼、生成工作與停止訊號、`app.state` 生成工作集合
- [x] 3.2 `egress.py`：抽出路由前半共用函式；`prepare_stream`、`run_stream`
- [x] 3.3 `providers.py`：抽出三家全文驗證函式；`stream_provider`（OpenAI 逐段、Anthropic 逐段／搜尋緩衝、Gemini 緩衝）
- [x] 3.4 `ollama_client.py`：`answer_stream`
- [x] 3.5 `app.py` 抽 `prepare_chat`、加 `/v1/chat/stream`；`api/conversations.py` 抽 `prepare_turn`、加會話串流端點；`models.py` `ChatResponse.stopped`（`exclude_if`）
- [x] 3.6 web：`api.ts` `streamRequest` 與錯誤文案補 `LOCAL_UNAVAILABLE`；`conversationApi.ts` 錯誤碼清單補 `LOCAL_UNAVAILABLE`；`App.tsx`、`Conversations.tsx`、`ChatResult.tsx`（草稿、停止鈕、已停止標示）

## 4. 驗證與收尾

- [x] 4.1 `make gate-pr` 綠；合入前合併態全量 `make gate`（`gate-eval` 須真 Ollama，由負責人跑）——2026-12-13 `make gate-pr` exit 0（gateway 1243、ops 326、web 318 全綠；zh-hant／secrets／openspec／agents 零發現）；全量 `make gate` 的 `gate-eval` 待負責人真 Ollama
- [ ] 4.2 **負責人真棧實錄（阻塞合入，proposal 未決 1）**：`make dev` 起服務，OpenAI、Anthropic、Ollama 各送一則 SAFE 長回答與一則 SENSITIVE（合成個資）回答，記首字時間與總時間（同題 JSON 端點對照）、遮罩還原正確、中途停止後上游計費停止（供應商用量頁）與輪次保存；Ollama 思考型模型長思考（> 60 秒無 `delta`）不斷線；原樣輸出與截圖貼 PR
- [x] 4.3 矩陣 M-210～M-219 轉 covered，守門改為實際檔名
- [x] 4.4 實作輪對抗通道評審（上限 1 輪）；PR 首屏列「design 決策 → 實作落點」對照表

## 5. Followup（不阻塞）

- [ ] 5.1 Gemini 逐段：串流 chunk 的列舉值逐段驗證（proposal 未決 2）。主人：@yue083139
- [ ] 5.2 本地思考過程逐段顯示（未決 3）。主人：@yue083139
- [ ] 5.3 「停止後續寫」與結尾驗證失敗時保留草稿供複製的取捨。主人：@yue083139

## 實作輪評審（4.4，2026-12-13）

- 紅隊 NOT CLEARED(0B/0M/1m)；架構 NOT CLEARED(1B/0M/1m)。
- 架構 B-1（淨回歸）：`contracts/openapi.yaml` 插入 `stopped` 時切斷 `instructions_status` 的 `default`／`description`，形成重複鍵；`yaml.safe_load` 靜默覆蓋致門禁假綠。修（c14ef1e）：鍵歸位；`ops/tests/test_contract_schema.py` 加拒重複鍵讀取器與兩欄預設斷言（變異實錄：還原舊契約 ⇒ 2 failed）。開方通道定點回驗 CLEARED。
- followup（不阻塞，主人：作者）：①架構 m-1 `test_no_inline_generation` 對「產生器內 await 本地巢狀函式」與 `streaming.py` 的 `body` 無覆蓋（行為測試 `test_streaming_disconnect` 兜底，變異 5 紅）；②紅隊 m-1 200 之前已斷線仍起生成工作、上游被呼叫一次（內容限可出境者，保存為 stopped 空回答）——建 `generation_response` 前先查 `request.is_disconnected()`；③架構未證實：停止後 3 次載入皆未見保存而顯示「生成結果未知」，之後 3 秒輪詢讀到完成輪次時提示可能殘留。
