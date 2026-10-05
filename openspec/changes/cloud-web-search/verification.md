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
真金鑰搜尋（M-061）未跑。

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
