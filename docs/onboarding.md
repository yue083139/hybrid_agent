# 新成員上手指南（從零開始）

> 版本 v0.1（2026-10-04）。讀完本文、照做到「第 6 步」，你就能在本機跑起專案、用 Claude Code 開發、送出第一個 PR。
> 開發方法的完整說明見 [`docs/workflow.md`](workflow.md)；工程規範見根目錄 [`CLAUDE.md`](../CLAUDE.md)。

## 0. 先知道這個專案在做什麼（3 分鐘）

hybrid_agent 是一個**本地／雲端混合 AI Agent 的中介層**：使用者每一則請求先在本機判斷有沒有個資、合約、公司機密或憑證——

- **安全** → 送雲端大型語言模型（GPT／Gemini／Claude）
- **敏感** → 遮罩後再送雲端，回應在本機還原
- **高危** → 只在本機 Ollama 處理或拒絕，內容不離開電腦

全專案**一律使用繁體中文**（文件、提交訊息、PR、介面文案），由門禁 `make gate-zh-hant` 檢查。

## 1. 帳號與權限

| 項目 | 要做的事 |
|---|---|
| GitHub | 有 GitHub 帳號，請負責人（@yue083139）把你加為 `yue083139/hybrid_agent` 的協作者（私人 repo），並到信箱或 GitHub 通知接受邀請 |
| Claude | Claude Code 需要 **Pro、Max、Team、Enterprise 或 Console** 帳號；**免費方案不能用**（官方文件 code.claude.com/docs/en/setup，2026-10-04 查閱） |
| 雲端 LLM 金鑰（選用） | OpenAI／Gemini／Anthropic 的 API 金鑰，只在開發 `provider-adapters` 卡或實測時才需要；**金鑰永不入庫、永不貼進對話或 PR** |

## 2. 安裝工具

下表「參考版本」是負責人機器 2026-10-04 的實測值（`<工具> --version` 原樣輸出），不必完全一致，但**主版本不要低於它**。

| 工具 | 用途 | 參考版本 | 安裝 |
|---|---|---|---|
| Git（Windows 請裝 Git for Windows） | 版本控制；Git Bash 也是 Claude Code 在 Windows 上的 shell | `git version 2.53.0.windows.1` | https://git-scm.com/downloads |
| GitHub CLI | clone、開 PR、看 CI | `gh version 2.98.0` | https://cli.github.com/ |
| Python | gateway | `Python 3.12.10` | https://www.python.org/downloads/ （需 3.12 以上） |
| uv | Python 套件管理 | `uv 0.11.7` | https://docs.astral.sh/uv/ |
| Node.js | openspec CLI、之後的 web 介面 | `v24.18.0` | https://nodejs.org/ |
| openspec CLI | 卡（提案）的驗證與歸檔 | `1.6.0` | `npm install -g @fission-ai/openspec@1.6.0`（**釘版本**，與 CI 一致） |
| GNU make | 門禁與常用指令入口 | `GNU Make 3.81` | macOS／Linux 內建；Windows：`winget install GnuWin32.Make`，再把 `C:\Program Files (x86)\GnuWin32\bin` 加進 PATH |
| Ollama | 本地推論 | `ollama version is 0.34.4` | https://ollama.com/download |
| Claude Code | AI 協作開發 | `2.1.288 (Claude Code)` | 見下方 |

### 安裝 Claude Code

官方建議用原生安裝程式（會自動更新）。以下指令逐字取自官方文件（2026-10-04 查閱）：

```powershell
# Windows PowerShell
irm https://claude.ai/install.ps1 | iex
```

```bash
# macOS／Linux／WSL
curl -fsSL https://claude.ai/install.sh | bash
```

其他方式：`winget install Anthropic.ClaudeCode`（不會自動更新，需定期 `winget upgrade Anthropic.ClaudeCode`）、`brew install --cask claude-code`、`npm install -g @anthropic-ai/claude-code`（需 Node.js 22 以上）。

裝完**開一個新終端機**確認：

```bash
claude --version     # 應印出版本號，例如 2.1.288 (Claude Code)
claude doctor        # 唯讀檢查安裝與設定
```

第一次執行 `claude` 會開瀏覽器登入你的 Claude 帳號。Windows 上若裝了 Git for Windows，Claude Code 會用 Git Bash 執行指令；找不到時依官方文件在 `settings.json` 設 `CLAUDE_CODE_GIT_BASH_PATH`。

### 準備本地模型（make dev 會自動處理）

可先手動下載；略過時 make dev 會在缺少模型時下載：

```bash
ollama pull qwen3:4b       # 約 2.5 GB，分類器預設模型
ollama list                # 應看到 qwen3:4b
```

4B 的固定調參探針三輪 27/27，完整鏈 P95 3.33 秒；完整安全驗收另見 `classifier-model-size`，調參結果不能當作出境驗收。

make dev 新建的 Ollama 服務會自動停用雲端；既有服務不合格時須先退出 Ollama 應用程式再重試。Ctrl+C 關閉本次建立的服務，沿用的 Ollama 不關閉；首次模型下載會保留，下次略過下載。

Ollama 服務必須停用雲端功能。若使用 Git Bash 啟動獨立服務，先設定 `OLLAMA_NO_CLOUD=1` 再執行 `ollama serve`；已啟動的服務不會因另一個 shell 設定而改變。`/api/status` 的 `cloud.disabled` 必須為 `true`，否則 gateway 會阻擋分類及本地生成。分類與偵測固定 `num_ctx=8192`（每塊 ≤3000 字且 UTF-8 ≤6000 位元組，最壞編碼仍在截斷線內），使用 f16 快取；不要再自行縮小上下文。模型閒置 10 分鐘後卸載，下一則請求重新載入。

歷史 14B 實錄有意保留：第一次載入約 90 秒，之後判定 4–9 秒（`probes/results/2026-10-03-ollama-qwen3-14b.txt`）。此為舊環境讀數，不能套用到新模型。

## 3. 取得程式碼

```bash
gh auth login                                   # 第一次用 gh 才需要
gh repo clone yue083139/hybrid_agent
cd hybrid_agent
git checkout dev                                # 開發都從 dev 開始，不在 main 上工作
make hooks                                      # 必做：裝 pre-push 鉤子（拒推 main／dev）
cp .env.example .env                            # .env 永不入庫
uv sync --project services/gateway
```

**Windows 使用者必看**：

- 一律在 **Git Bash** 跑 `make`；指令前加 `PYTHONUTF8=1`（或寫進 `~/.bashrc`：`export PYTHONUTF8=1`），否則中文輸出會亂碼或報錯。
- 本倉 `.gitattributes` 強制 LF；若你的 `git config --global core.autocrlf` 是 `true` 也沒關係，但**不要**手動把檔案轉成 CRLF。
- 從 PowerShell 用 `>` 重導向寫出的檔案是 UTF-16，會被門禁判紅——要寫檔請用 Git Bash 或編輯器。

## 4. 確認環境能跑

```bash
make help        # 列出所有目標
make gate-pr     # PR 門禁：lint＋單元測試＋繁體檢查＋金鑰檢查＋openspec 驗證
make web-install # 首次安裝前端依賴
make dev         # 一起起 Redis、Ollama、gateway 與前端熱更新
# 開啟 http://127.0.0.1:5173；就緒檢查：curl http://127.0.0.1:5173/readyz
```

`make gate-pr` 的認綠方式：pytest 末行是 `N passed`、兩支門禁印 `0 處簡體字`、`0 findings`、make 退出碼 0。**不要數 ✅，要讀這幾行。**

`make dev` 啟動前會重建 `dist`，開發時使用 5173 熱更新入口；8000 靜態畫面是啟動時快照。先依 [安全儲存維運](secure-storage-operations.md) 初始化本機金鑰；金鑰庫或會話不可用時不宣稱全棧就緒。Docker 的持久會話 Redis 在退出後保留，前端與 gateway 隨 Ctrl+C 清理；已存在的 Ollama 不關閉。

## 5. 第一次用 Claude Code 開發

```bash
cd hybrid_agent
claude
```

**一定要在專案目錄裡啟動**——專案的 `.claude/settings.json`（權限規則）、`.claude/skills/`（`/opsx:propose` 等指令）、`CLAUDE.md`（工程規範）只有在專案目錄啟動時才會生效。

進去後可以先試：

| 你打的字 | 會發生什麼 |
|---|---|
| `這個專案的分檔規則是什麼？` | Claude 讀 `CLAUDE.md` 回答 |
| `/opsx:explore` | 進入探索模式，和 Claude 討論一個想法 |
| `/opsx:propose <想做的事>` | 產生一張卡（proposal／design／specs／tasks） |
| `/opsx:apply` | 依卡的 tasks 實作 |
| `! git status` | `!` 開頭＝**你自己**在這個會話裡執行指令，輸出 Claude 看得到 |

### 推送規則（重要）

- **Claude 不推送**：專案權限設定擋掉 Claude **直接寫出的** `git push`；換寫法（如包在 `uv run` 裡）比對不到，但規則上仍屬禁止。Claude 提交完會把推送指令給你，你用 `!` 執行，例如：`! git push -u origin feat/xxx`。
- **不要直接推 `main`／`dev`**：pre-push 鉤子會擋——**前提是你跑過 `make hooks`**；加 `--no-verify` 就能跳過，而 GitHub 端**沒有**分支保護（免費方案私人 repo 不支援），所以這道防線只防手滑、不防故意繞過。合入一律經 GitHub 上的 PR。
- 開 PR、看 CI、貼 PR 評論，Claude 都可以用 `gh` 幫你做。

## 5b. 改用 Codex 開發（與 Claude Code 同一套紀律）

```bash
cd hybrid_agent
codex
```

同樣**一定要在專案目錄裡啟動**。Codex 讀的是各層的 `AGENTS.md`——它們由 `CLAUDE.md` 自動產生（`make sync-agents`），內容與 Claude 看到的規範相同，根目錄版多一張「Claude → Codex 對應表」。**規範只改 `CLAUDE.md`，不要手改 `AGENTS.md`**，漏產生或手改都會被 `make gate-agents` 擋下。

第一次啟動時 Codex 會問是否信任此專案：**選信任**，專案的 `.codex/rules/hybrid_agent.rules`（禁 `git push`、`rm -rf`）才會載入。

| 你打的字 | 對應 Claude 的 |
|---|---|
| `這個專案的分檔規則是什麼？` | 同左（Codex 讀 `AGENTS.md` 回答） |
| `$openspec-propose <想做的事>` | `/opsx:propose` |
| `$openspec-apply-change` | `/opsx:apply` |
| `$review-dispatch` | `Skill(review-dispatch)`（派評審前填九槽骨架） |
| `make review-codex CHANNEL=red DISPATCH=<派單檔>` | 派 finder-tail 子代理；Codex 在受評提交的一次性副本另起會話評審（可跑測試，改不到你的工作樹），回報寫到派單檔旁 |

- 推送規則同第 5 節：**Codex 不推送**，提交完由你自己推；規則只比對指令開頭，換寫法比對不到但仍屬禁止，最後防線是 pre-push 鉤子。
- Codex 桌面版的 CLI 可能不在 PATH，`make review-codex` 加 `CODEX=<codex.exe 完整路徑>`。
- Windows 第一次用 `make review-codex` 前先跑 `make codex-venv`：Store 版 Python 與 uv 預設的硬連結安裝在 Codex 沙箱內不可用，評審員會跑不了測試（派單前會自動預檢，不過時回報會寫明「未實跑」）。
- 評審內容會送到 OpenAI；倉內只有合成資料（紀律 11），派單不要貼真實個資或金鑰。
- Claude 寫的 PR 可以交給 Codex 評、反之亦然——兩者都算「與 PR 內容無關的另一頂層會話」。

## 6. 送出第一個 PR（建議練習：改一處文件錯字）

```bash
git fetch origin
git checkout --no-track -b docs/fix-typo origin/dev     # 從 origin/dev 開分支，不要追蹤 dev
# …改檔…
make gate-docs                                           # 純文件改動跑這支即可
git add -A && git commit -m "docs: 修正 onboarding 錯字"
git push -u origin docs/fix-typo
gh pr create --base dev --template .github/pull_request_template.md   # 帶出 PR 範本，會開編輯器
```

PR 首屏第一行寫**檔位**（S／B／C，判法見 `CLAUDE.md`），另寫「評審閉環否／測試與門禁綠否」兩行；上面的 `--template` 會帶出範本（`--fill` 會改用提交訊息當內文、不帶範本，別用）。

## 7. 常見問題

| 狀況 | 原因與處理 |
|---|---|
| `make: command not found`（Windows） | 沒裝 GNU make 或不在 PATH；見第 2 步 |
| 中文亂碼、`UnicodeDecodeError` | 少了 `PYTHONUTF8=1` |
| `gate-secrets` 報某檔「無法以 UTF-8 解碼或含 NUL 位元組」 | 檔案是 UTF-16 或其他編碼；改存 UTF-8 |
| push 被拒「main／dev 只能經 PR 合入」 | 鉤子正常運作；改推 feature 分支 |
| Claude 說它推不了 | 正常；用 `!` 自己推 |
| `/opsx:propose` 找不到 | 沒在專案目錄啟動 `claude`；`exit` 後 `cd hybrid_agent` 再開 |
| gateway 判定很慢或逾時 | Ollama 沒在跑或模型沒載入：`ollama list`、`curl -s localhost:11434/api/version` |
