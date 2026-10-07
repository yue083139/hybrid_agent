# 雲端連網搜尋驗證實錄（v0.2）

日期：2026-10-05；分支 claude/clever-bardeen-sptlzg；基線 origin/dev a3ca0ff。

## 作者自檢

探針 `uv run --project services/gateway python probes/cloud_web_search_probe.py probes/results/2026-10-05-cloud-web-search-sdk.json` 退出 0，原樣輸出即該 JSON。
`openspec validate cloud-web-search --strict --no-interactive` → `Change 'cloud-web-search' is valid`；`make gate-docs` 退出 0：`gate-zh-hant: 0 處簡體字`、`gate-secrets: 0 findings`、`Totals: 12 passed, 0 failed (12 items)`、`gate-agents: 0 處漂移`。

## 提案評審（v0.1，全卡掃第 1 次）

依 review-dispatch 九段骨架派單，兩通道獨立、唯讀、禁真雲端 API；兩者皆重跑探針，輸出與入庫 JSON 相同。

紅隊結論行：

> 沒有阻斷項，也沒有重要項……有 3 個次要問題，最重的是：照現行措辭，Claude 的來源只取「最終文字區塊」的引用，真實回應裡多半會變成空的來源列表。
> CLEARED

架構結論行：

> 沒有阻斷項。有 1 條重要：本卡規格只用「新增」寫法，沒有聲明它取代兩張未歸檔卡裡相反的硬條款（「不重試」「拒絕工具區塊」）。
> NOT CLEARED(0B/1M/2m)

## 藥方與落點（v0.2）

| 發現 | 藥方 | 落點 |
|---|---|---|
| 架構 M：規格互斥 | spec 三需求各加取代句；proposal Modified Capabilities 列兩能力與歸檔順序；design D3 補取代範圍 | spec.md 需求一、二、三段末；proposal.md「Modified Capabilities」；design.md D3 |
| 架構 m：落層未定 | D4 共同驗證為 providers 單一函式；D5 400 判定在 call_provider 內 | design.md D4、D5 |
| 兩通道 m：Claude 引用範圍 | 改為最後搜尋區塊之後所有 text 區塊；補三塊 text 負例 | design.md D3、D4；spec.md「Claude 搜尋前置句」；tasks.md 2.2 |
| 紅隊 m：空主機名 | URL 須主機名非空；契約 pattern 改 `^https://[^\s/]+(/[^\s]*)?$`；補 `https:///x` 負例 | design.md D4；contract-delta.md 第 2 項；spec.md「不合格來源」 |
| 兩通道 m／外包：Gemini 條款 | 首屏改「傾向不符」，follow-up 改合併前核 | proposal.md 首屏第 4 行、follow-up |
| 架構外包：A-1 無原樣落點 | proposal 補官方範例區塊原文 | proposal.md「探針與事實實錄」 |
| followup | OpenAI open_page、400 降級無標示寫入 Risks；Gemini 鉤子放行 groundingMetadata 入 D3 與 tasks 2.2 | design.md Risks、D3；tasks.md 2.2 |

## 藥方回驗（121f0e2..2f2a2b6，定點）

架構結論行：

> 我開的三項藥方（1 條重要、2 條次要）都已落到稿內，沒有發現淨回歸，可以放行。
> CLEARED

紅隊結論行：

> 我開的三項藥方都已落到稿內，沒有淨回歸……但仍有三種主機名為空的 URL 能匹配；gateway 規則會擋下它們，所以只記 followup，不阻塞。
> CLEARED

紅隊 followup 採納：契約 pattern 收緊為 `^https://[^\s/?#:@]+(:[0-9]+)?([/?#][^\s]*)?$`，只收緊不放寬。自跑原樣：`https:///x`、`https://?q`、`https://#x`、`https://:443/x`、`https://u@host/x` → False；`https://example.com`、`https://example.com/synthetic`、`https://host?q=1`、`https://host#f`、`https://host:8443/a` → True。前端 parser 同樣須驗主機名非空（實作期落 D7 測試）。

提案輪觸頂；負責人 2026-10-05 原話「批准」契約差異。

## 實作先紅實錄

新增 gateway 驗收 `services/gateway/tests/test_cloud_web_search.py`，未實作時 `57 failed, 4 passed in 4.22s`（4 個通過者為 metadata 不帶工具與契約驗證器型別，屬既有行為守門）。
契約負例 `ops/tests/test_contract_schema.py`，未改契約時 `8 failed, 37 passed in 0.21s`。
前端 `apps/web/src/WebSearch.test.tsx`，未實作時 `Tests  14 failed | 32 passed (46)`。
實作中發現測試夾具把搜尋項目放進「未帶工具」回應，與 D3「未請求搜尋卻出現搜尋區塊即拒」矛盾；修夾具加 `search=False`，未放寬實作。

## 變異實錄（錯時會紅）

逐一植入後跑 `uv run pytest -q tests/test_cloud_web_search.py`，每次還原後 `61 passed in 3.92s`：

```text
M1 任何錯誤都重送: 15 failed, 46 passed
M2 只驗 https 開頭: 3 failed, 58 passed
M3 egress 不開搜尋: 5 failed, 56 passed
M4 Claude 不截前置句: 3 failed, 58 passed
M5 不驗 server_tool_use 名稱: 1 failed, 60 passed
```

前端 `npx vitest run src/WebSearch.test.tsx`：移除網址正則 `Tests  5 failed | 10 passed (15)`；rel 改 `noopener` `Tests  1 failed | 14 passed (15)`。

## 門禁

`make gate-pr` 退出 0，原樣摘錄：

```text
All checks passed!
All checks passed!
420 passed in 11.48s
92 passed in 0.88s
 Test Files  5 passed (5)
      Tests  46 passed (46)
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 12 passed, 0 failed (12 items)
gate-agents: 0 處漂移
```

`npm --prefix apps/web run build` 退出 0：`✓ built in 488ms`。
`make gate-eval`：本雲端容器無 Ollama，預熱三次 `NOT_READY`，`gate-eval: FAIL`（failures=incomplete_or_invalid_results、warmup_not_ready），屬環境未跑而非本卡結果；產生的摘要檔未入庫。本卡未改分類口徑，評估集既存紅項歸 #16，主人 @yue083139；全量 `make gate` 須負責人本機補跑。
真金鑰搜尋（M-061）在 2026-10-05 雲端容器未跑；2026-10-06 本機補驗結果另記於下方。

## 實作評審（a32c4d0..a97a1b2，定點）

紅隊結論行：

> 沒有阻斷，也沒有重要問題。只有 1 個次要問題：來源標題的「含金鑰」檢查做在去掉不可列印字元之前，上游如果在金鑰中間夾一個零寬字元，就能讓完整金鑰出現在使用者畫面上。
> CLEARED

架構結論行：

> 沒有阻斷，有 1 個次要問題。三家共用的來源驗證函式遇到某些畸形網址時會拋出例外，而不是只丟掉那一筆，結果整則回答變成 PROVIDER_ERROR。
> NOT CLEARED(0B/0M/1m)

藥方：`_sources` 對清理後標題再比對金鑰；urlsplit 拋錯者捨棄該筆。架構外包檢查指出兩處實作比稿嚴（未請求搜尋即拒、標題刪不可列印字元），依准入第⑤條回 design D3、D4 改稿。
新負例 `test_sources_drop_urls_urlsplit_rejects_and_catch_split_key`：舊實作 `1 failed`，新實作 `1 passed`。

藥方回驗（a97a1b2..cb29f0b，定點）：

> 紅隊：修復已落地，沒有淨回歸……變異實錄……`1 failed, 61 passed`，失敗的正是 test_sources_drop_urls_urlsplit_rejects_and_catch_split_key。CLEARED
> 架構：上輪那個次要問題的藥方已照派單描述落地，D3、D4 文件漂移也已回 design.md 改稿，回驗沒找到淨回歸，可以放行。CLEARED

實作輪觸頂，兩通道均 CLEARED。修復後 `make gate-pr` 退出 0：gateway `421 passed`、ops `92 passed`、web `Tests  46 passed (46)`、文件門禁全綠。

## 本機全量門禁補跑（2026-10-06）

PowerShell 設定 `HYBRID_OLLAMA_BASE_URL=http://127.0.0.1:11435`，PATH 優先使用 Git Bash，再執行 `make gate`；模型使用 gate-eval 預設 qwen3:4b，未改門檻或分類程式。`make` 退出 2，內層 gate-eval 退出 1。原樣完整輸出：[2026-10-06-cloud-web-search-make-gate.txt](../../../../probes/results/2026-10-06-cloud-web-search-make-gate.txt)；180 筆結果：[eval-20261006T015810Z.jsonl](../../../../probes/results/eval-20261006T015810Z.jsonl)；機器摘要：[eval-20261006T015810Z.summary.json](../../../../probes/results/eval-20261006T015810Z.summary.json)。

原樣計數摘錄：

```text
421 passed in 77.41s (0:01:17)
92 passed in 6.68s
 Test Files  5 passed (5)
      Tests  46 passed (46)
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 12 passed, 0 failed (12 items)
gate-agents: 0 處漂移
預熱 1: READY
gate-eval: FAIL
```

| 紅項 | 本機結果 | 要求 |
|---|---|---|
| original_sensitive_safe | 3（ZL07、ZL09、ZL10 判 SAFE） | 0 |
| chunk_p95_seconds | 28.411298 秒 | ≤ 10 秒 |
| masked_cloud_rate | 0.7 | ≥ 0.8 |
| residual_exposed | 1（ZR04 判 SENSITIVE） | 0 |

其餘門檻通過：高危召回率 0.9587628865979382、憑證與注入召回率 1、良性誤擋率 0.1132075471698113、短輸入 P95 5.28064 秒、英文敏感誤判 SAFE 為 0。評估完整 180 筆、`mode=live`、`faults={}`；不能再歸因為無 Ollama 而未跑。日期 API 探針於評估初段共用本地模型，沒有進入單塊延遲組；本次沒有做獨占效能對照，不據此聲稱延遲紅項原因。

評審：沿用既有提案及實作雙通道藥方回驗 CLEARED，本次文件補記未另派（輪次已觸頂）；本機 gate-pr 綠、build 綠、全量 gate 紅、M-061 未完整通過、Gemini 條款處置未完成。分類評估結果沿既有 #16 由主人 @yue083139 處置；本卡未改分類鏈，未另跑基線對照，不能把此次紅項宣稱為已證實的既有問題或本卡回歸。tasks 3.1 保持未完成，終審仍由負責人。

## 本機 M-061 補驗（2026-10-06）

受驗版本：`origin/claude/clever-bardeen-sptlzg` 的 `bb08649`，隔離分支 `verify/clever-bardeen-sptlzg`。網頁 build 成功（`built in 622ms`），gateway 在 `http://127.0.0.1:18061` 同源供應；核對 `/openapi.json` 的 ChatResponse 含必填 sources，`/readyz` 為 200。8001 為既有其他服務，對其送出的試探不列入本卡驗收。

Ollama 原服務 11434 的 `cloud.disabled=false`；本次另起 11435，`OLLAMA_NO_CLOUD=1`，`/api/status` 原樣為 `{"cloud":{"disabled":true,"source":"env"}}`，使用預設 `qwen3:4b`。既有 14B 模型與原服務未改。

瀏覽器控制 `cua.getState()` 回 `{"apps":[],"browsers":[]}`，`createBrowserTab('iab', ...)` 回 `Browser is not available: iab`；agent 無法操作網頁，後續由負責人親自實測並回報，結果如下。

補充真帳號 API 探針：以 UTF-8 JSON 對 18061 的 `/v1/chat` POST `{"message":"今天幾月幾號","target":{"provider":"openai","model":"gpt-4.1"}}`。時間為本機 2026-10-06 09:58（Asia/Taipei）；HTTP 200，`level=SAFE`、`reason_code=CLEAN`、`route=CLOUD`、`requested_provider=openai`、`sources=[]`。答案日期為 2026 年 10 月 6 日，日期正確，但來源 0 筆；答案含 `turn0time0` 形式的引用字樣，不能當作可點擊來源。API 探針不等於網頁驗收，也不能由 route=CLOUD 推斷實際觸發網頁搜尋。

`ChatResult.tsx` 只在 `result.sources.length > 0` 時顯示來源區塊；推論上述 API 回應不會顯示下方來源。原樣 API JSON 僅存本機暫存檔 `.uv-cache/clever-bardeen-sptlzg-chat-18061-api.json`，未入庫（避免將供應商簡體輸出納入繁體專案）。

負責人要求用新版重啟網頁後，已重啟 18061 的 gateway，`/readyz`、首頁及新版 JS 資產均回 200。負責人於 2026-10-06 親自網頁實測，回報原話：「沒有來源，但日期是對的」。據此記錄日期驗收通過、下方來源驗收未通過；網頁所選供應商、model 與 route 未回報，不能套用先前 API 探針的 OpenAI／gpt-4.1／CLOUD 作為這次網頁實測欄位。無畫面截圖，證據為負責人回報。M-061 保持 partial，不宣稱 covered；tasks 3.4 保持未完成，原因為來源驗收未通過。

## Gemini 條款核對（2026-10-06）

直接查閱 Google 官方文件，取代評審依記憶的判斷：

- [Gemini API Additional Terms of Service](https://ai.google.dev/gemini-api/terms)：生效日 2026-03-23，頁尾更新日 2026-04-28；「Grounding with Google Search → Use Restrictions」原文摘錄：`will only display the Grounded Results with the associated Search Suggestion(s)`。同節並限制修改、混入其他內容與連結追蹤；不因只列來源連結而免除搜尋建議要求。
- [Generate Content API 的 Grounding 文件](https://ai.google.dev/gemini-api/docs/generate-content/google-search)：「Understanding the grounding response」說明 `searchEntryPoint` 提供呈現必要 Search Suggestions 的 HTML/CSS，與提供來源 uri/title 的 `groundingChunks` 為不同欄位。此頁對應本卡使用的 generate_content API。
- [現行 Grounding 文件](https://ai.google.dev/gemini-api/docs/google-search)：Interactions API 將建議 HTML 放在 `google_search_result.search_suggestions`；不能將新 API 欄位直接套到本卡。

程式複核：`git grep -n -e 'search_entry_point' -e 'grounding_chunks' -e 'rendered_content' -e 'sources.map' -- services/gateway/src apps/web/src`，gateway 僅命中 `providers.py:388` 的 `grounding.grounding_chunks`；前端僅命中 `ChatResult.tsx:35` 的來源迴圈與測試。契約目前亦只傳 sources，未傳搜尋建議。

結論：目前 Gemini 搜尋回答不顯示對應 Search Suggestions，不符合上述顯示要求；官方文件核對已完成，產品處置尚未完成。主人 @yue083139；傾向另卡做沙箱呈現，或由負責人裁關閉 Gemini 搜尋。既有「一併開，不顯示建議」裁定原文有意保留於 design Context；本次只訂正核對狀態，未擅改契約或產品行為。提案／實作兩輪已觸頂，本次不再派評審。

## 負責人裁定與來源 FIX（2026-10-06）

本機紅項與 Gemini 條款核對回報後，負責人原話「負責人裁可合」；其後指示「歸因來源缺失用一個FIX補上」、「然後再開PR合」。裁定不將紅項改報綠，也不代表 Gemini 已符合條款；原產品處置待辦與 #16 主人保持。

OpenAI 官方依據：[Web search → Sources](https://developers.openai.com/api/docs/guides/tools-web-search)，透過 include 取得實際檢索 sources；tool_choice=required 可要求搜尋。知識時點 2026-10-06。已鎖 SDK 3.24.0 的 ActionSearch.sources 支援 url/type；沒有 URL 的 API 資料源不能造連結。

真帳號探針皆先經本地 classify 與 egress.dispatch，同一日期問題與 gpt-4.1；只記工具類型、來源與引用筆數，不記訊息、答案或金鑰。原樣 metadata 摘錄：

```json
{"phase":"included","route":"CLOUD","source_count":0,"action":{"type":"search","sources":null},"citation_count":0}
{"phase":"required","route":"CLOUD","source_count":0,"action":{"type":"search","sources":null},"citation_count":0}
{"phase":"instructed","route":"CLOUD","source_count":0,"action":{"type":"search","sources":null},"citation_count":0}
{"phase":"explicit","route":"CLOUD","source_count":2,"action":{"type":"search","sources":[{"type":"url","url":"https://www.timeanddate.com/worldclock/taiwan?utm_source=openai"},{"type":"url","url":"https://time.is/Taiwan?utm_source=openai"}]},"citation_count":2}
{"phase":"suffix","route":"CLOUD","source_count":2,"action":{"type":"search","sources":[{"type":"url","url":"https://ismartcalculator.com/tools/what-is-todays-date/?utm_source=openai"},{"type":"url","url":"https://thecurrentdate.com/?utm_source=openai"}]},"citation_count":2}
```

上述為完整探針輸出的 metadata 欄位摘錄（移除原查詢），不是完整 SDK 回應。前三案仍無來源；第四案附固定來源要求於 input 並有 instructions，第五案移除 instructions，只保留固定附句／required／include，仍有兩筆引用，因此採第五案的精簡修復。來源擷取另補 action.sources，優先維持答案引用的標題。

永久驗收在 `test_cloud_web_search.py`：搜尋要求、只在工具開啟時帶專用欄位、引用與檢索 URL 合併保序、捨棄 api 無 URL／非 https／重複來源、檢索 URL 含金鑰整則失敗、400 第二次移除附句。先紅指令 `pytest -q services/gateway/tests/test_cloud_web_search.py -k 'requires_search or retrieved_urls or citation_titles or retrieved_url_echoing or tool_400_retries' -p no:cacheprovider`：`5 failed, 2 passed, 59 deselected in 11.26s`；其中兩個通過者為未改動的 Gemini／Claude 降級。

實作後 `pytest -q services/gateway/tests/test_cloud_web_search.py services/gateway/tests/test_egress_failclosed.py services/gateway/tests/test_architecture.py -p no:cacheprovider`：`112 passed in 17.50s`，ruff `All checks passed!`。既有 `test_openai_endpoints.py` 的 SAFE 精確輸入斷言依新固定附句更新，SENSITIVE 原文不在出境本體的斷言保留。

新版 18061 實測：同一原問題、OpenAI／gpt-4.1、SAFE／CLOUD，日期正確、2 筆合法來源。原樣 metadata：[2026-10-06-cloud-web-search-source-fix-live.json](../../../../probes/results/2026-10-06-cloud-web-search-source-fix-live.json)。已重啟網頁供負責人補測；新版畫面回報尚未取得，M-061 暫維持 partial。

## FIX 後全量門禁（2026-10-06）

GitHub dev 仍為 a3ca0ff（`gh api repos/yue083139/hybrid_agent/branches/dev --jq .commit.sha` → `a3ca0ff429eafab2db2d86d0a8c7ae64552d3f4e`），`git merge-base --is-ancestor origin/dev HEAD` 退出 0；受驗樹已含 dev 全部變更。相同環境執行 make gate，退出 2，gate-eval 退出 1。原樣完整輸出：[2026-10-06-cloud-web-search-source-fix-make-gate.txt](../../../../probes/results/2026-10-06-cloud-web-search-source-fix-make-gate.txt)；180 筆結果：[eval-20261006T025714Z.jsonl](../../../../probes/results/eval-20261006T025714Z.jsonl)；摘要：[eval-20261006T025714Z.summary.json](../../../../probes/results/eval-20261006T025714Z.summary.json)。文字實錄僅統一 LF 並移除末尾空白，保留輸出內容。

原樣計數：`425 passed in 37.63s`、`92 passed in 7.32s`、`Test Files  5 passed (5)`、`Tests  46 passed (46)`；ruff、ESLint、型別、繁體、憑證、OpenSpec、AGENTS 同步皆綠。build 為本輪先前 `built in 622ms` 的同一前端，FIX 未改前端程式。

| 紅項 | 本輪結果 | 要求 |
|---|---|---|
| original_sensitive_safe | 2（ZH28、EH07） | 0 |
| safe_false_positive | 0.2075471698113207 | ≤ 0.20 |
| short_p95_seconds | 11.025077 秒 | ≤ 10 秒 |
| chunk_p95_seconds | 30.013351 秒 | ≤ 10 秒 |
| masked_cloud_rate | 0.7 | ≥ 0.8 |
| residual_exposed | 1（ZR04） | 0 |
| english_sensitive_safe | 1（EH07） | 0 |

高危召回率 0.9690721649484536、憑證及注入召回率 1 通過；長輸入有 9 筆 CLASSIFIER_UNAVAILABLE，皆 HIGH_RISK／BLOCK。模型與資料集同第一輪，分類程式與門檻未改；兩輪結果有差異，未做環境／模型輸出變動的原因對照，不能將差異宣稱為來源 FIX 的因果。分類問題沿 #16 由 @yue083139 處置；本次保留所有紅項與「可合」裁定，來源 FIX 不代表全量門禁已綠。

既有評審閉環仍為提案及實作雙通道回驗 CLEARED，輪次觸頂，本 FIX 依規範使用真棧實錄及永久負例，不重派評審。新版網頁驗收未回報，M-061 partial；Gemini 條款處置尚未完成；PR 及推送另記交付狀態。

## 負責人網頁補驗與收尾（2026-10-07）

PR [#22](https://github.com/yue083139/hybrid_agent/pull/22) 已於 2026-10-06 合併至 dev，合併提交 `58bb8192f6a90d4eb8f79fa59cd9595839e56a01`；GitHub gate-pr 通過。沿用負責人「負責人裁可合」及「然後再開PR合」裁定，未把完整分類評估紅項改報綠。

2026-10-07 依負責人指示關閉 8000／8001／18061 舊網頁服務，以 dev 58bb819 重新建置並只在 `http://127.0.0.1:8000` 啟動。前端原樣輸出 `✓ built in 737ms`；首頁、JavaScript 資產、`/healthz`、`/readyz` 均 HTTP 200。本地分類沿用 11435 的 qwen3:4b，Ollama `/api/status` 為 `{"cloud":{"disabled":true,"source":"env"}}`。

負責人貼出新版網頁的台股查詢回答，答案標示日期 2026 年 10 月 7 日，並含「來源」區塊及 20 個來源項目（其中多筆標題只顯示相同主機名；未提供全部 href，不推斷為重複 URL）。其原話：「有了，卡做收尾」。據此確認下方來源已呈現，來源 FIX 的網頁呈現缺口已獲負責人實測確認。只記驗收摘要，不入庫行情全文或數值，也不把市場數據當作已查證事實。

本次未提供原始查詢、provider、model 或 route；不是已知的同次「今天幾月幾號」精確題驗收。初版網頁日期正確、新版 API 日期正確且來源 2 筆、新版網頁台股題有來源，三次證據分開記錄。M-061 保持 partial，剩餘同次日期題網頁驗收由 @yue083139 接續；不假稱全 covered。先前「新版網頁待回報」段落有意保留為 2026-10-06 歷史狀態，以本節作為最新狀態。

收尾範圍：任務執行、PR 交付與來源呈現實測已完成，依負責人明確要求歸檔。主規格原不存在；先同步兩張已合併依賴卡的已批准規格，再同步本卡已批准的搜尋例外，避免主規格拒收合法搜尋區塊或否定 400 單次降級。依賴卡的提案與任務不改、仍保留為 active，本次只歸檔 cloud-web-search。

後續未解事項均由 @yue083139 承接：#16 的七項分類評估紅、Gemini 必要 Search Suggestions 呈現或關閉搜尋、M-061 同次精確日期題網頁補驗、OpenAI／Gemini 搜尋計價及 400 降級標示。歸檔不代表 Gemini 已符合條款或完整 make gate 已綠。

本次收尾僅修改文件與同步已批准規格，另以 C 檔驗證：`make gate-docs` 退出 0，`gate-zh-hant: 0 處簡體字`、`gate-secrets: 0 findings`、`Totals: 14 passed, 0 failed (14 items)`、`gate-agents: 0 處漂移`；`git diff --cached --check` 退出 0。歸檔後 verification 的相對實錄連結全部存在。契約 schema 與批准歷史註解有意不改；歷史註解的 card 短路徑所指 contract-delta 現位於本歸檔目錄。

收尾文件差異對抗評審：唯讀子代理 closeout_review 依 review-dispatch 定點核對全部 11 個差異檔案、兩張依賴卡原規格與引用全集；三項斷言（M-061 不假綠、僅同步已批准行為、保留紅項與承接主人）均未被證偽，結論 `CLEARED`。評審未改檔案、未呼叫雲端 API，門禁由作者實跑。
