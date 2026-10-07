# OpenSpec 狀態核對與批次歸檔（2026-10-07）

檔位：C（更新文件、同步已批准規格與歸檔；未改程式、契約或評估門檻）。
主人：@yue083139；核對基線：dev `3ec269b42201be1ae6b764f5b70d9054e1d8f370`。
需求來源：負責人「更新一下現在的openspec，把可以歸檔的歸檔(看一下commit和pr)」。

## 決策與歸檔範圍

以已批准、已合併且交付範圍完成為判據；不只看 checklist。七張交付卡歸檔至 `openspec/changes/archive/2026-10-07-<卡名>/`；未結清的整體安全驗收、瀏覽器驗收與新功能草案保留 active。原 S 檔卡的檔位與批准歷史保留，本次 C 檔只處理交付狀態。

| 卡 | 提交／PR 證據 | 處理與保留事項 |
|---|---|---|
| [masked-prompt-tuning](../../openspec/changes/archive/2026-10-07-masked-prompt-tuning/tasks.md) | [PR #4](https://github.com/yue083139/hybrid_agent/pull/4)，`2fe15fd` | 模組交付歸檔；注入主防線由 #5 接手，完整評估門檻仍保留 |
| [prompt-injection-layer](../../openspec/changes/archive/2026-10-07-prompt-injection-layer/tasks.md) | [PR #5](https://github.com/yue083139/hybrid_agent/pull/5)，`3d3ec92` | 模組與呼叫端已交付；英文政策由 #9 接手，歸檔 |
| [classifier-english-coverage](../../openspec/changes/archive/2026-10-07-classifier-english-coverage/tasks.md) | [PR #9](https://github.com/yue083139/hybrid_agent/pull/9)，`62b27b2` | 終審「批准可合」，補勾 3.4，提示詞改善歸檔；EH07 不認通過 |
| [api-key-vault](../../openspec/changes/archive/2026-10-07-api-key-vault/tasks.md) | [PR #12](https://github.com/yue083139/hybrid_agent/pull/12) CLOSED，head `2b75856`；[PR #19](https://github.com/yue083139/hybrid_agent/pull/19) MERGED，`4c5291b` | 完整 head 是 dev 祖先，整合交付歸檔；不把 CLOSED 寫成 MERGED，不補造 macOS／Linux 探針 |
| [provider-adapters](../../openspec/changes/archive/2026-10-07-provider-adapters/tasks.md) | PR #19 與 [issue #17 實測](https://github.com/yue083139/hybrid_agent/issues/17#issuecomment-5988131156) | 真模型清單與 OpenAI 回答 200；補勾 3.2、3.3，歸檔；指定瀏覽器驗收留 web-console |
| [gemini-anthropic-cloud](../../openspec/changes/archive/2026-10-07-gemini-anthropic-cloud/tasks.md) | [PR #20](https://github.com/yue083139/hybrid_agent/pull/20)，`eeebf0b`；[PR #21](https://github.com/yue083139/hybrid_agent/pull/21) 產品驗收及 [issue #18 收尾](https://github.com/yue083139/hybrid_agent/issues/18#issuecomment-6033613050) | 三家金鑰與回答已由使用者驗通；補勾 3.3、3.4，按接線範圍歸檔；M-035／M-039 仍 partial |
| [anthropic-thinking-blocks](../../openspec/changes/archive/2026-10-07-anthropic-thinking-blocks/tasks.md) | PR #21，`a3ca0ff`；[PR #22](https://github.com/yue083139/hybrid_agent/pull/22)／[#23](https://github.com/yue083139/hybrid_agent/pull/23) 的 dev 網頁更新紀錄 | 終審「合入dev」，修復後真 HTTP 200；補勾 2.5，歸檔；不假稱本次重新啟動服務 |

## 保留 active 的卡

| 卡 | 已更新的事實 | 未完成判據與主人 |
|---|---|---|
| risk-gate-mvp | #11／#19 已合併，180/180 已跑；5.2 執行與實錄補完 | 原 D6 全量安全／延遲仍 FAIL，5.4 明列剩餘驗收；#16，@yue083139 |
| classifier-model-size | 現行 4B 已由 #19 整合，不能再說「預設未切換／完整門禁未跑」 | #14 OPEN；獨立選型裁定、實作評審與 PASS 未閉環，@yue083139 |
| classifier-semantic-crosscheck | 實作已由 #19 整合；3.3 改為實際交付方式並勾選 | #16 OPEN，3.2 完整驗收仍未閉環，@yue083139 |
| web-console | #6／#10 已合併，金鑰庫與雲端已接通 | 2.6 正式同源與開發代理的瀏覽器 PUT／DELETE、3.1 負責人截圖未取得，@yue083139 |
| cloud-model-tiers | [PR #24](https://github.com/yue083139/hybrid_agent/pull/24) 只交付需求草案 | 0/9；官方清單探針、S 檔定稿與實作未開始，@yue083139 |
| chat-history-persistence | PR #24 只交付需求草案 | 0/12；契約／migration 批准與持久會話實作未開始，@yue083139 |

classifier-zh-coverage 只在未合併工作樹中，不從倉外工作樹帶入或擅自歸檔。既有 `2026-10-07-cloud-web-search` 歸檔保留，其 Gemini Search Suggestions、M-061 同次精確日期題、搜尋計價與 400 降級標示仍由 @yue083139 承接。

## 主規格同步

- risk-classification：先同步 PR #11／#19 已批准的基礎分類，再合入 #4 一致性與兩級輸出、#5 注入防線、#9 英文政策與零放行門檻。基礎卡仍 active，規格中的 MUST 是驗收要求，並不聲稱真模型已達標。
- egress-routing：同步已批准的分類路由、遮罩還原、故障零出境、來源與日誌規則；metadata 入口沿 #19 已批准的 egress 入口，與當則對話的 dispatch 分開表述。
- credential-vault：同步已交付的加密、主密鑰信任、竄改拒絕與不回顯要求。
- cloud-providers：同步已交付的 OpenAI 接線；第一階段其他供應商待補的歷史文字改指向已交付的 additional-cloud-providers，搜尋行為依 cloud-web-search。
- additional-cloud-providers、anthropic-text-extraction、cloud-web-search 已由 #23 同步；本次保留原檔，不用 #20／#21 的舊 ADDED delta 蓋掉搜尋白名單與 400 單次降級。
- chat-history-persistence 的 MODIFIED 草案不進主規格，現行 `/v1/chat` 維持單輪。

七卡主規格已評估並同步後，以 `openspec archive <卡名> --yes --skip-specs` 歸檔；避免 CLI 重放舊 delta 覆蓋最新規格。七卡 artifact graph 原樣皆 `proposal=done,specs=done,design=done,tasks=done`，任務補記後均無未勾項。

CLI 對四張舊卡的繁中提案標題提示缺少英文 `## Why`／`## What Changes`，為非阻斷 warning；原提案內容與批准歷史保留。歸檔後 active 與主規格的 strict 驗證全通過。

## 核對原樣輸出

以下為 `gh pr list --state merged --limit 30 --json number,state,mergeCommit,url` 的欄位摘錄；`gh pr view 12 --json number,state,headRefOid,url` 另核 #12。未保存 author、電子郵件、使用者原文、金鑰或回答正文。

```text
PR #4  MERGED 2fe15fddf679996db9af61613e42ac53537e8202
PR #5  MERGED 3d3ec9237ff84c6f758c84523795821952bffe67
PR #9  MERGED 62b27b26b18215543fcfaad786e4c01b4e25f409
PR #11 MERGED 22b2d99dbbaf4198aec04ccf679c7672b106948a
PR #12 CLOSED head=2b758565d48dc694f498d20983095f9fcd2360f5
PR #19 MERGED 4c5291ba5e778938165ee27a44539b00aef1fed8
PR #20 MERGED eeebf0bfc20a6693c4a28df4ce7d03165114e61e
PR #21 MERGED a3ca0ff429eafab2db2d86d0a8c7ae64552d3f4e
PR #22 MERGED 58bb8192f6a90d4eb8f79fa59cd9595839e56a01
PR #24 MERGED 3ec269b42201be1ae6b764f5b70d9054e1d8f370
```

逐筆 `git merge-base --is-ancestor <上述提交或 head> 3ec269b` 的原樣輸出：

```text
PR#4 ancestor_exit=0
PR#5 ancestor_exit=0
PR#9 ancestor_exit=0
PR#11 ancestor_exit=0
PR#12 ancestor_exit=0
PR#19 ancestor_exit=0
PR#20 ancestor_exit=0
PR#21 ancestor_exit=0
PR#22 ancestor_exit=0
```

原批准用語分開保存：「本卡收斂＋另開注入卡」、「維持規則＋偵測器」、「批准可合」、「19可合，看一下前面的pr有沒有需要關閉或修改的」、「合入dev」。不得把這些交付裁定解讀為完整評估通過。

最新已入庫全量評估摘要仍 `passed=false`，180 筆，七項紅：original_sensitive_safe、safe_false_positive、short_p95_seconds、chunk_p95_seconds、masked_cloud_rate、residual_exposed、english_sensitive_safe。原樣全文見 [FIX 後 make gate](../../probes/results/2026-10-06-cloud-web-search-source-fix-make-gate.txt) 與 [摘要](../../probes/results/eval-20261006T025714Z.summary.json)。本批不重跑真模型，不改矩陣 coverage，不推定來源 FIX 造成指標差異。

## 引用與有意不改

歸檔前已 `git grep -n -E 'masked-prompt-tuning|prompt-injection-layer|classifier-english-coverage|api-key-vault|provider-adapters|gemini-anthropic-cloud|anthropic-thinking-blocks' -- :/` 列全集。驗收矩陣的卡名、程式註解及契約歷史註解是穩定卡名，保留；凍結契約不改。`probes/reviews/openai-plan-{red,arch}.md` 的舊完整路徑與行號為當時 HEAD 的派單實錄，有意不改，新位置由本報告表格映射。舊提案與驗證實錄的「當時待合／未跑」段落保留，最新狀態在 proposal 與 tasks 的 2026-10-07 節明列。`docs/reports/2026-10-13-midterm.md` 是既有報告快照，不覆寫其排程與歷史階段。

`.env`、金鑰庫與未合併工作樹不參與此純文件批；跨卡引用以穩定卡名保留。歸檔後檢查所有新增 Markdown 相對連結存在，三個既有主規格與驗收矩陣逐位元不變。

## 本批驗證

`make gate-docs` 退出 0，原樣：`gate-zh-hant: 0 處簡體字`、`gate-secrets: 0 findings`、`Totals: 13 passed, 0 failed (13 items)`、`gate-agents: 0 處漂移`。首次 strict 檢查指出新 credential-vault Purpose 少於 50 字；補完整用途後通過，未改需求。

作者核對歸檔完整性與相對連結，原樣：`archives=7; preserved_files=41; immutable_files=18; relative_links=16; result=PASS`。41 份原卡檔案全部保留；除 proposal／tasks 的狀態補記，其餘原卡檔案內容不變；18 份不可變檔案包含契約、矩陣、三份既有主規格及 PR #24 兩張草案。比對統一 LF／CRLF 後核對內容，未改原樣實錄。`git diff --check` 退出 0。

本批 C 檔 diff 對抗評審：`make review-codex CHANNEL=red` 的隔離會話核對 `3ec269b..dadf44b`，預檢通過、退出碼 0、結論 `CLEARED`；[原樣回報](2026-10-07-openspec-status-closeout.review-red.md) 已保存。評審獨立實跑文件門禁、祖先與完整性核對，未改真實工作樹。其沙箱 GitHub 讀取遭網路權限拒絕，因此遠端批准留言由作者透過 gh 核對，不假稱由評審重查。原功能卡評審閉環與本批文件評審分開認列。未重跑產品測試或全量模型評估，既存七項 FAIL 保留。
