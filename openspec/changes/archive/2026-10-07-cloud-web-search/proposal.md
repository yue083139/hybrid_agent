# 雲端連網搜尋提案（v0.2）

檔位：S；主人：@yue083139；基線：origin/dev a3ca0ff；狀態：提案紅隊與架構均 CLEARED（含藥方回驗），契約差異負責人 2026-10-05 原話「批准」；2026-10-06 負責人原話「負責人裁可合」，後指示「歸因來源缺失用一個FIX補上」、「然後再開PR合」，來源 FIX 已合併於 PR #22，2026-10-07 負責人確認網頁有來源並要求收尾。

## 首屏決策摘要

- 三家雲端對話開啟官方搜尋工具（OpenAI web_search、Claude web_search_20250305、Gemini google_search），SAFE 與 SENSITIVE 皆開／代價是搜尋關鍵字多一個外流對象與每次搜尋費用／由合成線路的工具欄位與 HIGH_RISK、判定故障零出境負例證偽。
- 只回最終文字，來源以新增的 `sources` 欄位回傳並顯示為外連／代價是一項契約變更（0.4.0）／由契約 schema、來源驗證負例與前端連結屬性測試證偽。
- 模型不支援工具而回 400 時，同一則不帶工具重送恰一次／代價是打破「不重試」的單一例外／由 400 之外的錯誤零重送、總 POST ≤ 2 的負例證偽。
- Gemini 搜尋建議（searchEntryPoint）目前不顯示／2026-10-06 已核官方條款，搜尋回答須伴隨對應搜尋建議，現況不符合該要求／核對證據見 verification.md「Gemini 條款核對」；傾向另卡做沙箱呈現，處置待負責人裁。
- 「今天幾號」答對且附來源須真金鑰驗收／2026-10-06 初版網頁日期正確但沒有來源，FIX 後 OpenAI API 日期正確且來源 2 筆／2026-10-07 網頁台股題來源已顯示；精確日期題的同次網頁補驗未提供，M-061 維持 partial。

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
- 2026-10-06 來源 FIX：OpenAI 明確要求網頁來源並強制搜尋，索取實際檢索 URL 補足答案引用；代價為強制工具使用可能增加延遲與費用。原文或 masked 的選擇仍由 egress 決定，400 降級移除固定搜尋附句。決策與證偽見 design「來源缺失 FIX」。

## Capabilities

### New Capabilities

- `cloud-web-search`：三家搜尋工具的開啟範圍、回應擷取、來源欄位、400 降級與前端呈現。

### Modified Capabilities

兩項既有能力仍在未歸檔卡、openspec/specs 尚無，無法寫 MODIFIED 差異，改由本卡 spec 各需求明文取代，限搜尋工具情形：
- `additional-cloud-providers`（gemini-anthropic-cloud）「固定錯誤與文字輸出」之「不重試」與「拒絕工具」。
- `anthropic-text-extraction`（anthropic-thinking-blocks）之「拒絕未知或工具區塊」。
收尾同步順序：先將上述兩張已合併卡的已批准規格同步至 openspec/specs，再同步本卡搜尋例外並歸檔。本次不替依賴卡宣稱驗收完成或歸檔；取代句進主規格，來源與決策見 verification.md「負責人網頁補驗與收尾」。

## Impact

providers.py、egress.py、models.py、contracts/openapi.yaml、前端 api.ts／ChatResult.tsx、對應測試與矩陣。不改分類口徑、金鑰庫、migration、模型清單端點。

## 探針與事實實錄

知識時點：2026-10-05。Claude 官方 https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool 已讀原文（工具版本、回應區塊、pause_turn、引用展示義務、每千次 10 美元）；其回應範例首塊為 `{"type": "text", "text": "I'll search for when Claude Shannon was born."}`，之後為 server_tool_use、web_search_tool_result，再為 `"Based on the search results, "` 與帶 citations 的 text 共多塊。OpenAI 與 Google 文件網域被本環境出口代理擋（`EGRESS_BLOCKED`：developers.openai.com、ai.google.dev、docs.cloud.google.com），改以已鎖 SDK 型別定義為準。
指令：`uv run --project services/gateway python probes/cloud_web_search_probe.py probes/results/2026-10-05-cloud-web-search-sdk.json`，退出 0；原樣輸出在該 JSON：版本 openai 3.24.0／anthropic 1.11.0／google-genai 2.28.0；三家 tools 欄位依序為 `{"type":"web_search"}`、`{"type":"web_search_20250305","name":"web_search","max_uses":3}`、`{"googleSearch":{}}`；OpenAI output_types=[web_search_call,message]、annotations 含 url_citation；Claude block_types=[server_tool_use,web_search_tool_result,text] 含 web_search_result_location 引用；Gemini grounding_chunks 解析出 uri／title、part_keys=[[text]]；三家工具 400 依序拋 BadRequestError／BadRequestError／ClientError，status=400；key_in_url 全 false；success_source=synthetic_transport。

## 驗收與 follow-up

提案／實作各一輪紅隊＋架構；先紅後實作；`make gate` 全量、前端 build。真搜尋在本機網頁問「今天幾月幾號」驗收（M-061）；初版日期正確但無來源，FIX 後 OpenAI／gpt-4.1 API 日期正確且來源 2 筆，2026-10-07 負責人確認新版網頁台股題有來源並要求收尾；精確日期題同次補驗由 @yue083139 承接，矩陣維持 partial。
Follow-up（主人 @yue083139）：Gemini 搜尋建議顯示條款已核實，現況缺少必要搜尋建議；傾向另立卡做沙箱呈現，或由負責人裁關閉 Gemini 搜尋，處置未完成須在 PR 首屏揭露；核對 OpenAI／Gemini 搜尋計價；400 降級後的回答無搜尋且使用者無從分辨，是否需要標示另議。
