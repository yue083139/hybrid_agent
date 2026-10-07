# 雲端連網搜尋設計（v0.2）

## Context

三家轉接器在 providers.py 皆不傳工具：OpenAI `responses.create` 無 tools、Gemini 只關自動函式呼叫、Claude 解析遇未知區塊即拒。負責人 2026-10-05 實測日期錯答並裁定開啟連網搜尋，問答原文：範圍「SAFE 與 SENSITIVE」、來源「加 sources 欄位」、Gemini「一併開，不顯示建議」、不支援時「不帶搜尋重送一次」。
官方對標與探針原樣輸出見 proposal.md「探針與事實實錄」；合成線路不能證明真帳號會觸發搜尋。

## Goals / Non-Goals

目標：雲端回答可查即時資訊、來源可見、既有出境邊界不退化。
不包含：注入日期提示、web_fetch、動態過濾（程式執行）、搜尋次數或網域設定介面、Gemini 搜尋建議 HTML、串流、多輪續傳 pause_turn。

## Decisions

### D1 開啟範圍與零出境不變

`call_provider` 新增關鍵字參數 `web_search: bool`，egress 對 SAFE 與 SENSITIVE 一律傳 True；HIGH_RISK、判定故障、ollama 路徑不經 call_provider，維持零雲端呼叫。SENSITIVE 仍只送 masked，搜尋關鍵字由供應商從 masked 生成；負責人已知「遮罩漏網即一併進搜尋引擎」並裁定開啟。
證偽欄｜可證偽：既有 `test_egress_failclosed.py`、`test_additional_cloud_endpoints.py` 的零 GET／POST 案例不改仍綠；新增 SENSITIVE 線路斷言請求本體只含 masked 且帶工具。

### D2 三家請求形狀

OpenAI：`tools=[{"type":"web_search"}]`，不傳 user_location（不外送位置）。Claude：`tools=[{"type":"web_search_20250305","name":"web_search","max_uses":3}]`；選基本版是因 20260209 起預設經程式執行沙箱過濾，會多出程式執行區塊與另一條執行面。Gemini：`tools=[Tool(google_search=GoogleSearch())]`，保留 `automatic_function_calling.disable=True`。三家仍 max 4096 tokens、60 秒總時限、固定目的地、trust_env=False、無 redirect；模型清單與連線測試不帶工具。
證偽欄｜可證偽：探針 wires 原樣顯示三家 tools 欄位；實作測試對合成 transport 斷言同欄位、metadata 端點無 tools。

### D3 回應擷取：只回最終文字

OpenAI：維持 `status=completed` 與 `output_text` 非空；output 項目只允許 message、web_search_call、reasoning，其他（含 function_call）拒絕。Claude：允許 text、thinking、redacted_thinking、`server_tool_use`（name 必為 web_search）、`web_search_tool_result`（content 為結果陣列或錯誤物件）；答案取**最後一個搜尋區塊之後所有** text 區塊串接，無搜尋時取全部 text；stop_reason 只收 end_turn，pause_turn 等一律 PROVIDER_ERROR。未請求搜尋（含 400 降級後）卻出現 OpenAI web_search_call 或 Claude 搜尋區塊即拒，屬上游異常；Gemini 的 grounding_metadata 是被動附屬欄位而非動作區塊，未請求時忽略且不取來源。Gemini：沿用單一 STOP candidate 與 parts 欄位白名單，`grounding_metadata` 只讀不影響答案；既有 Gemini 回應列舉驗證鉤子須放行帶 groundingMetadata 的回應（實作測試經鉤子覆蓋）。
本條取代 anthropic-text-extraction「拒絕未知或工具區塊」與 additional-cloud-providers「拒絕工具」，僅限上列搜尋區塊與項目。
證偽欄｜屬取捨：Claude 只取最後搜尋之後的文字，代價是若模型把結論寫在搜尋之前會被截掉；理由是官方範例搜尋前文字為「我將搜尋……」的過場句。由「前置句不進答案」「未知區塊、錯誤 name、pause_turn 拒絕」負例驗收。

### D4 來源擷取與驗證

OpenAI 取 message 內 `url_citation` 的 url／title；Claude 取最後搜尋區塊之後**所有** text 區塊 citations 中 `web_search_result_location` 的 url／title；Gemini 取 `grounding_chunks[].web` 的 uri／title。共同規則由 providers 內**單一函式**實作，三家共用；egress 收到 ProviderAnswer 後只做型別檢查。只收 `https://` 開頭、主機名非空、長度 ≤ 2048、無空白與控制字元的 URL，不合格者**捨棄該筆**；urlsplit 拋錯者亦捨棄該筆；title 先刪不可列印字元（含零寬字元）再比對金鑰，去頭尾空白、截 300 字元，空則以 URL 主機名代之；依 URL 去重保序，最多 20 筆。來源或答案含完整金鑰 ⇒ 整則 PROVIDER_ERROR。SENSITIVE 的來源不做占位符還原（還原只作用於答案）。不在日誌記錄來源。
證偽欄｜可證偽：`javascript:`、`http:`、`https:///x`（空主機名）、超長、含換行、重複 URL、21 筆、含金鑰各一負例；Claude 三塊 text 引用分散於各塊；SENSITIVE 來源原樣。

### D5 不支援工具的單次降級

僅生成請求、且 SDK 拋出 HTTP 400（openai／anthropic `BadRequestError`、google-genai `ClientError` 且 code=400）時，以相同 model、相同 message、無 tools 重送恰一次，其 sources 為空；重送再失敗 ⇒ PROVIDER_ERROR。401／403／429／5xx／timeout／解析失敗不重送。重送在同一 60 秒總時限內。400 判定與重送統一在 call_provider 內處理（egress 只見固定 PROVIDER_ERROR，無從區分 400）。此條取代 additional-cloud-providers「不重試」於此單一情形。
證偽欄｜屬取捨：重送內容與目的地不變，不新增外流對象；代價是 400 若非工具所致會多一次相同請求（上限 2 次 POST）。由「400 → 第二請求無 tools、總 POST=2」「429／500 → POST=1」負例驗收。

### D6 契約與型別

依 contract-delta.md：`ChatResponse.sources` 必填，元素 `Source{url,title}`；路由非 CLOUD／CLOUD_MASKED 時 `maxItems: 0`。gateway 以 `ProviderAnswer(text, sources)` 取代 call_provider 回傳字串，egress 只接受此型別，否則 PROVIDER_ERROR。批准前不改 contracts/ 與對外型別。
證偽欄｜可證偽：`ops/tests/test_contract_schema.py` 對新 schema 驗正負例；架構測試仍只許 egress 匯入 providers。

### D7 前端呈現

api.ts parser 驗證 sources 為陣列、每筆 url 以 `https://` 開頭且主機名非空的字串、title 字串，否則視為無效回應；ChatResult 在答案下列「來源」，`<a href target="_blank" rel="noopener noreferrer nofollow">`，文字為 title，React 文字節點呈現，不用 innerHTML。
證偽欄｜可證偽：前端測試斷言連結屬性、`javascript:` 來源使整則被拒、空陣列不顯示區塊。

## Risks / Trade-offs

搜尋引擎收到由 masked 文字生成的關鍵字 → 負責人已裁開啟，遮罩殘留沿 #16 追蹤；OpenAI web_search_call 除搜尋外還有 open_page／find_in_page 動作（SDK 型別），由供應商端開頁，不新增本機外流對象；400 降級後回答無搜尋且不標示 → follow-up；搜尋費用 → Claude max_uses=3，其他兩家由模型決定、帳單核對列 follow-up；Gemini 條款 → 已核實必要搜尋建議未顯示，處置待負責人裁（見 Open Questions）；模型不見得對「今天幾號」觸發搜尋 → M-061 真帳號驗收，失敗時回報負責人再議注入日期。

## Migration Plan

探針與四件套 → 提案雙通道 → 負責人批准契約 → 先紅驗收 → 實作 → `make gate` → 實作雙通道 → 負責人推送／PR。回退即還原本卡 PR，無資料遷移。

## Open Questions

契約差異已由負責人 2026-10-05 原話「批准」。Gemini 搜尋建議條款於 2026-10-06 已核實，要求搜尋回答伴隨對應搜尋建議；目前不顯示的實作不符合該要求。原裁定「一併開，不顯示建議」有意保留為歷史裁定，不代表已符合條款。未決：傾向另卡做沙箱呈現，或關閉 Gemini 搜尋；須負責人裁，合併前處置未完成不能宣稱已符合條款。證據見 verification.md「Gemini 條款核對」。

## 來源缺失 FIX（2026-10-06，取代 D2／D4／D5 的 OpenAI 部分）

負責人原話：「負責人裁可合」、「歸因來源缺失用一個FIX補上」、「然後再開PR合」。真帳號探針：單加 include、再加 required、再加 instructions，皆來源 0 筆；將網頁來源要求附在既有 input 後，兩次探針均得 2 筆引用（原樣 metadata 見 verification）。

OpenAI 帶搜尋時附 `tool_choice=required`、`include=[web_search_call.action.sources]`，並於已由 egress 選定的原文或 masked 文字後附固定句「請搜尋網頁確認答案，附上至少一個實際 https 網頁來源。」；不附位置、日期或其他使用者資料。400 降級移除上述兩個欄位、tools 及固定附句，使用原始 message 重送，仍最多 2 個 POST／60 秒；未開搜尋與 metadata 不變。證偽欄｜可證偽：合成線路驗輸入只含原始 masked 與固定句，降級第二次不含搜尋要求；故障零出境測試維持。

來源優先取答案 url_citation，再補搜尋 action.sources 中 type=url 的網址；沒有標題者由既有驗證器以主機名代替。兩類均經同一 _sources 驗證、去重及 20 筆上限；沒有 URL 的時間等資料源不偽造連結，不從答案文字猜網址。證偽欄｜可證偽：無引用但有實際檢索 URL 時可顯示；api 無 URL、非 https、重複與含金鑰 URL 的負例；引用標題優先。取得來源不是保證每個模型必然找到來源，M-061 仍須新版實測。
