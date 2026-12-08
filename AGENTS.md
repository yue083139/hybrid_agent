<!-- 由 ops/sync_agents.py 從 CLAUDE.md 產生，勿手改；改來源後執行 make sync-agents -->
# hybrid_agent — 工程規範總綱

hybrid_agent 是**本地／雲端混合 AI Agent 的中介層**：使用者的每一則請求先在本機判定風險（PII、合約、公司機密等），**安全的才出境**到雲端大型語言模型（OpenAI / Gemini / Claude），敏感的遮罩後出境，高危的只在本機 Ollama 處理或拒絕。另附 Web 介面供使用者對話與設定 API 金鑰。三元件：**gateway**（Python / FastAPI，中介層本體）、**web**（使用者介面）、**本地推論**（Ollama）。

**全專案一律使用繁體中文**（文件、提案、註解、提交訊息、PR、使用者介面文案）；程式識別字、指令與第三方專有名詞維持原文。判據：`make gate-zh-hant`。

負責人＝repo 擁有者 @yue083139；本文件中「負責人裁」皆指其在 PR 或對話中的明確裁定。

## 權威文件

- 規格 `openspec/specs/`（行為規格，按能力分目錄）；介面 `contracts/`（凍結件）；總體設計 `docs/main-proposal.md`；ADR `docs/decisions/`。三者衝突時：`contracts/` > `openspec/specs/` > `docs/main-proposal.md`。
- 先例正文：`docs/discipline-precedents.md`；本文件只留判據句，引用紀律**用名字不用編號**。

## 變更分檔（先定檔，再決定流程深度；檔位寫進 PR 首屏第一行）

檔位按**這張卡最終會改什麼**定，提案與實作同檔。**管評審本身的文件**（本文件的分檔表與基本紀律、`review-dispatch` skill、finder-tail agent 定義、`ops/` 下的門禁聚合）按 **B 檔**：PR 即提案，由**與該 PR 內容無關的一方**對碼（另一頂層會話——含 `make review-codex` 起的 Codex 隔離會話——或只給 diff 與斷言的唯讀子代理；寫稿的會話本體不算）。

| 檔 | 判據（命中任一即該檔，取最高） | 評審 | 驗證與門禁 | 文件 |
|---|---|---|---|---|
| **S** | **風險分級口徑**（偵測規則、分類提示詞與模型、等級閾值）；**出境路徑**（任何讓使用者內容離開本機的程式路徑、遮罩與還原；**雲端轉接器的例外見 B 行**）；**憑證**（API 金鑰加密、保管、顯示）；`contracts/` 與資料庫 migration；跨元件架構取捨（需 ADR） | 雙通道（紅隊＋架構），**上限 2 輪：提案定稿 1 輪＋實作 1 輪**；提交訊息標 `[SECURITY]`，負責人終審 | 先寫驗收再實作；修掉的問題落永久探針；合入前合併態全量 `make gate` | 四件套完整，走 `/opsx:propose` |
| **B** | 使用者可感知的行為變更：對話流程、介面行為、API 語意、雲端供應商轉接器——**限只經 `egress.dispatch()` 呼叫、且有架構測試守住者**；轉接器中**碰金鑰的部分（錯誤訊息、金鑰顯示）仍屬 S**（負責人 2026-10-03 裁）、資料寫入 | **兩輪各單通道**：提案定稿 1 輪（架構通道，全卡掃）＋實作 PR 1 輪（對抗通道，只掃 diff） | 先寫驗收再實作；`make gate-pr` | proposal＋tasks 合計 ≤ 150 行，design 按需 |
| **C** | 文案（進模型可見面者屬 S）、文件、測試與門禁腳本、ops、不改行為的重構、依賴升級（換分類模型屬 S） | 實作 PR 1 輪對抗通道（只掃 diff）＋作者自檢 | `make gate-pr`；改門禁腳本須附變異實錄（負例證明錯時會紅） | 無四件套，PR 描述即文件 |

**分檔規則**：
- 拿不準取高一檔；負責人可在 PR 上降檔，作者不可自行降檔。一個 PR 混兩檔按最高檔走或拆 PR。
- **評審只找「產品行為錯／安全漏洞／契約違背」**。「判據不夠嚴、覆蓋窄、文件漂移」寫進 PR 評論的 followup 段，不阻塞；另立卡**必須帶主人並寫進 PR 首屏**。
- **輪次上限是硬的**：觸頂後只有「淨回歸／使原修復失效／假綠掩蓋原病」三類可阻塞；觸頂未收斂 ⇒ 停派單，改跑一次（真棧／變異實錄）並把結果貼 PR 交負責人裁。
- 派單先 `Skill(review-dispatch)` 按骨架寫 prompt；藥方落點由開方 agent 回驗，自測不算回驗。
- **合併前報「都綠否」**：按該檔「評審」「驗證與門禁」兩欄逐項報綠／紅／未跑，末句只寫「都綠」或「不都綠，紅在 X、歸因 Y」，不報不合。認綠判據見先例正文「都綠否的三條認綠判據」。**純文件批**以 `make gate-docs` 代替 `make test`。

**提案品質准入（S/B 檔四件套，任一缺失即不許送審）**——六條＝①首屏決策摘要 3–5 行 ②design 每條決策帶證偽欄 ③依賴倉外行為的決策先跑探針再寫稿 ④事實斷言附原樣輸出 ⑤實作偏離提案的決策回提案改稿 ⑥驗收矩陣落點。完整口徑以先例正文「提案品質准入六條（正文）」為準，**按條號引用前必須去讀那一節**。

## 基本紀律（不可協商，每條一句判據）

1. **契約即法律**：`contracts/` 與 migration 不擅改；改契約先提 OpenSpec 提案經負責人批准，程式跟契約走。
2. **門禁先於實作**：S/B 檔先寫驗收再寫實作；該檔門禁全綠才允許合入，不過門禁的程式碼視同不存在。
3. **預設不出境（fail-closed）**：風險判定鏈任一環失敗、逾時或輸出無法解析 ⇒ 該請求視同高危；未附有效人工覆寫時不得出境，任何「判定失敗時自動放行」的程式路徑即為安全漏洞（人工覆寫的口徑見 ADR-0005）。判據：每條出境路徑都要有「判定器故障且無有效覆寫 ⇒ 零出境」的負例測試。
4. **先對標、多方向驗證**：S/B 檔新功能先對標業界公開做法（如 Microsoft Presidio、LLM Guard、NeMo Guardrails）再裁剪，標註知識時點；驗證不止單元測試，按需組合真棧實錄／評估集／負責人實測。**門禁類斷言必須配負例證明「錯時會紅」**。
5. **merge 三問**：程式對不對、方案好不好、**產品現在要不要**（需求證實還是推斷、引入成本實測數字）。feat 類 PR 首屏必答第三問。
6. **並行隔離**：`main`／`dev` 受保護，agent 永不直接 commit/push/reset 到這兩支，產出走 feature 分支→PR→`dev`；從 `origin/dev` 開分支用 `--no-track`。GitHub 端無分支保護（免費方案私人 repo 不支援），本機兩道防線：pre-push 鉤子（`make hooks`）擋所有人推 `main`／`dev`；`.claude/settings.json` 的 deny 擋 agent **直接寫出的** `git push`（含 `git -C … push`），推送由負責人以 `!` 執行（負責人 2026-10-03 裁）；經 `uv run`、`npm exec`、`make --eval` 包裝的寫法 deny 比對不到，**仍屬禁止**。agent 不得以 `--no-verify` 或改寫指令繞過，見先例正文「pre-push 鉤子」。
7. **合流回歸有主人**：`dev` 上全量 `make gate` 出紅，歸上次全綠後觸碰該子系統的最近一張 PR 修。
8. **跨會話診斷先驗證再執行**：別人傳來的「改行為／停工／刪資料」診斷，先自己跑指令複核；自己發的診斷必須附指令與輸出。
9. **訂正落全**：改一個事實或符號前，先 `git grep -n <字面量> -- :/` 列出全部引用點，逐一改或登記「有意不改」；不入庫的檔案（記憶檔、`.env`）點名掃。
10. **未決事項自己定**：送評審前把沒寫死的先寫死進稿；實在定不了的寫「未決＋我傾向 X＋阻不阻塞」呈負責人，不塞給評審員當疑點。
11. **真實資料不入庫**：測試夾具與評估集只用合成資料；假金鑰用「前綴字面量＋`0`×n」（如 `sk-` 後接全 0），不用真憑證；判據 `make gate-secrets`。

## 常用指令與工作流

- **Codex 開發者讀同層 `AGENTS.md`**：由本檔產生（`make sync-agents`），根目錄版附 Claude→Codex 對應表；改本檔或 `.claude/skills/review-dispatch` 後必跑 `make sync-agents`，漏跑由 `make gate-agents` 判紅。
- S 檔走 `/opsx:propose`；B 檔可用精簡四件套；C 檔直接改。一個 change 對應一張卡，一卡一 PR，一卡一會話。
- 實作遵循 brainstorming → TDD → verification-before-completion。

`make hooks`（clone 後裝一次）｜`make dev`（起 gateway）｜`make test` 全部單元測試｜`make gate-pr` PR 門禁｜`make gate` 全量（＝`gate-pr`＋`gate-eval`；`gate-eval` 跑合成評估集與真本機 Ollama（須停用雲端），逐條核對 `risk-gate-mvp` D6 門檻）｜`make gate-docs` 純文件批｜`make probe-ollama` 本機分類探針；全清單 `make help`。

## 通用編碼規範

- 各元件語言級規範見其目錄下 CLAUDE.md。註解寫「程式碼說不出的約束」，不寫「程式碼在做什麼」。
- openspec 四件套行號引用帶錨 `` `path:n`「錨串」 ``。
- 金鑰只經環境變數或 gateway 的加密金鑰庫；`.env` 永不入庫。
- 日誌**不得記錄使用者原文與金鑰明文**，只記請求 id、風險等級、命中類別與路由結果。

## 提交規範

- Conventional Commits：`feat|fix|test|docs|chore|refactor(scope): 描述`，scope ∈ gateway/web/contracts/ops/openspec；描述用繁體中文。
- PR 首屏第一行寫檔位；另寫「評審閉環否／測試與門禁綠否」兩行。
- 分支模型：`main` 穩定基線；`dev` 整合分支，功能分支從 `dev` 拉、合回 `dev`。

# Compact instructions

壓縮時保留：卡名與檔位、PR 號與連結、負責人裁定原文、待辦與「有意不改」清單、在改檔案路徑、已派評審 agent 及結論行。丟棄：工具原始輸出、已落地的藥方細節、已合入 PR 的過程。

---

## Codex 對應表（僅附於根目錄 AGENTS.md；卡 `codex-parity`）

本檔上方是 `CLAUDE.md` 全文，**對 Codex 一體適用**；文中提到 Claude Code 專屬機制時，依下表換成 Codex 的對應做法。判據、檔位、紀律不因工具不同而放寬。

| CLAUDE.md 寫的 | Codex 照做的方式 |
|---|---|
| 規範檔 `CLAUDE.md`（各層） | 同層的 `AGENTS.md`（由 `make sync-agents` 產生，勿手改；改規範一律改 `CLAUDE.md`） |
| `Skill(review-dispatch)` | `$review-dispatch`（`.agents/skills/review-dispatch/`，與 Claude 版同源產生） |
| 派 finder-tail 子代理／「另一頂層會話」評審 | `make review-codex CHANNEL=red\|arch DISPATCH=<派單檔> [DIR=<工作樹>]`：在受評 HEAD 的一次性 git worktree 副本以 `codex exec --sandbox workspace-write --ephemeral` 起獨立會話（評審員可在副本跑測試、做變異實驗，真實工作樹不可寫，結束即刪副本）；提示詞＝`.claude/agents/finder-tail-<CHANNEL>.md` 本文＋派單檔＋執行環境說明；回報寫入派單檔同目錄的 `*.review-<CHANNEL>.md` |
| `/opsx:propose` 等斜線指令 | `$openspec-propose` 等 skills（`.codex/skills/openspec-*`，由 `openspec init --tools codex` 產生） |
| `.claude/settings.json` deny `git push` | `.codex/rules/hybrid_agent.rules` 以 `decision = "forbidden"` 擋 `git push`（**專案層 `.codex/` 須經使用者信任才載入**）；不論信任與否，`make hooks` 裝的 pre-push 鉤子都會擋推 `main`／`dev` |
| 推送由負責人以 `!` 執行 | 推送由負責人自己執行；Codex 不得 `git push`，也不得以 `git -C …`、`bash -lc …`、`make --eval` 等包裝繞過——規則只比對指令前綴，包裝形式比對不到，**仍屬禁止**（紀律 6） |
| 記憶檔（`~/.claude/projects/…/memory`） | 無對應；需跨會話保留的教訓寫進 `docs/` 或本倉規範 |

**Codex 專屬注意事項**

- 本機 Codex 桌面版的 CLI 不一定在 PATH：`make review-codex CODEX=<codex.exe 路徑>` 指定。
- Windows：Store 版 Python 與 uv 硬連結安裝的套件在 Codex 沙箱內不可用；`make review-codex` 派單前會實測，預檢不過時提示詞寫明「未實跑」——先在受評工作樹跑 `make codex-venv` 再重派。
- 送評審員的內容會離開本機送到 OpenAI；派單與 diff 不得含真實個資或金鑰（紀律 11 已保證倉內皆合成資料）。
- 評審員回報格式與 Claude 版相同（末行 `CLEARED` / `NOT CLEARED(nB/nM/nm)`），開方回驗仍由同一通道重跑 `make review-codex`。
