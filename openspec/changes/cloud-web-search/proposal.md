# 雲端連網搜尋提案（v0.1）

檔位：S；主人：@yue083139；基線：origin/dev a3ca0ff；狀態：提案待雙通道評審，契約差異待負責人批准。

## 首屏決策摘要

- 三家雲端對話開啟官方搜尋工具（OpenAI web_search、Claude web_search_20250305、Gemini google_search），SAFE 與 SENSITIVE 皆開／代價是搜尋關鍵字多一個外流對象與每次搜尋費用／由合成線路的工具欄位與 HIGH_RISK、判定故障零出境負例證偽。
- 只回最終文字，來源以新增的 `sources` 欄位回傳並顯示為外連／代價是一項契約變更（0.4.0）／由契約 schema、來源驗證負例與前端連結屬性測試證偽。
- 模型不支援工具而回 400 時，同一則不帶工具重送恰一次／代價是打破「不重試」的單一例外／由 400 之外的錯誤零重送、總 POST ≤ 2 的負例證偽。
- Gemini 搜尋建議（searchEntryPoint）不顯示／代價是可能不符 Google 條款，原文在本環境無法取得／不可證偽，屬負責人取捨。
- 「今天幾號」答對須真金鑰驗收／代價是本輪不能宣稱真帳號會搜尋／由 M-061 未跑標記證偽。

矩陣落點：新增 M-057～M-061。

## Why

負責人實測：問「今天幾月幾號」，OpenAI／Gemini 都回成功，但答成「2023年10月4日」。根因是三家轉接器都沒有傳工具、程式刻意拒收工具區塊，模型只能憑訓練資料作答。負責人裁定「開啟連網搜尋」（2026-10-05，問答選項原文）。
第三問：需求已證實（負責人實測錯答）；成本為 Claude 官方公告每千次搜尋 10 美元另計 token，OpenAI／Gemini 計價本環境無法取得原文，留待負責人帳單核對。

## What Changes

- 三家生成請求加入搜尋工具；模型清單、連線測試不變。
- 回應解析接受搜尋工具區塊／項目，只取最終文字；擷取引用來源（https、去重、上限 20）。
- **BREAKING**：`ChatResponse` 新增必填 `sources`（非雲端路由為空陣列），契約 0.3.0 → 0.4.0；精確差異見 contract-delta.md，批准前不改 contracts/。
- 400 單次不帶工具重送；其他錯誤仍不重送。
- 前端答案下方列「來源」外連。

## Capabilities

### New Capabilities

- `cloud-web-search`：三家搜尋工具的開啟範圍、回應擷取、來源欄位、400 降級與前端呈現。

### Modified Capabilities

無；additional-cloud-providers 仍在未歸檔卡，本卡以新能力補充其「不傳工具」「不重試」兩處，於 design 註明取代範圍。

## Impact

providers.py、egress.py、models.py、contracts/openapi.yaml、前端 api.ts／ChatResult.tsx、對應測試與矩陣。不改分類口徑、金鑰庫、migration、模型清單端點。

## 探針與事實實錄

知識時點：2026-10-05。Claude 官方 https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool 已讀原文（工具版本、回應區塊、pause_turn、引用展示義務、每千次 10 美元）。OpenAI 與 Google 文件網域被本環境出口代理擋（`EGRESS_BLOCKED`：developers.openai.com、ai.google.dev、docs.cloud.google.com），改以已鎖 SDK 型別定義為準。
指令：`uv run --project services/gateway python probes/cloud_web_search_probe.py probes/results/2026-10-05-cloud-web-search-sdk.json`，退出 0；原樣輸出在該 JSON：版本 openai 3.24.0／anthropic 1.11.0／google-genai 2.28.0；三家 tools 欄位依序為 `{"type":"web_search"}`、`{"type":"web_search_20250305","name":"web_search","max_uses":3}`、`{"googleSearch":{}}`；OpenAI output_types=[web_search_call,message]、annotations 含 url_citation；Claude block_types=[server_tool_use,web_search_tool_result,text] 含 web_search_result_location 引用；Gemini grounding_chunks 解析出 uri／title、part_keys=[[text]]；三家工具 400 依序拋 BadRequestError／BadRequestError／ClientError，status=400；key_in_url 全 false；success_source=synthetic_transport。

## 驗收與 follow-up

提案／實作各一輪紅隊＋架構；先紅後實作；`make gate` 全量、前端 build。真搜尋由負責人在本機網頁問「今天幾月幾號」驗收（M-061），未跑保持 uncovered。
Follow-up（主人 @yue083139）：核對 Gemini 搜尋建議顯示條款；若條款要求顯示，另立卡做沙箱呈現或關閉 Gemini 搜尋。
