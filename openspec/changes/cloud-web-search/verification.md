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

提案輪觸頂；契約差異待負責人批准。
