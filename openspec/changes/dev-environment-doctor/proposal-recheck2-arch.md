## 0 抬頭
評審對象＝`proposal.md`、`design.md`、`specs/dev-environment-doctor/spec.md`、`tasks.md` @ v0.2；矩陣 M-085
基線＝dev 804c7a9b5e7d757f65e0e57b09b2a6bcf4544e42；本輪 commit 範圍＝`604b29d..62b4dce`（請自行 `git show`）
通道＝架構；禁改工作樹；禁跑呼叫雲端 API 或需真金鑰的指令
知識時點＝2026-12-04

## 1 範圍
本輪＝定點回驗前次 1 個重要證據缺口及外包檢查；不重開無關設計
本卡至今全卡掃次數＝1（B 檔提案全卡掃已完成）

## 2 斷言清單
A-1 | 結論＝Windows Ollama 後備路徑沿用現行查找函式，並由 `spawn_owned` 用該函式回傳值啟動 `ollama serve`；探針把路徑權限錯誤獨立標為 `UNREADABLE` | 稿內落點＝`design.md` D2 及「Ollama 啟動器查找」摘錄；`probes/dev_environment_doctor_probe.py` | 理由＝doctor 不得把不可讀的啟動器當成可用依賴 | 已自對碼＝原樣探針輸出：`dev.ollama_service=UNSAFE`、`dev.ollama_launcher=UNREADABLE`；`ops/dev.py` 程式摘錄顯示 Windows fallback 與啟動呼叫同用 `ollama_executable()` | 請證偽
A-2 | 結論＝OpenSpec CLI 缺失阻塞 `gate-pr` profile，該依賴經 `gate-docs` 到 `gate-openspec` 完整連接；不阻塞 `dev` | 稿內落點＝`design.md` D3 及 Makefile 摘錄；`proposal.md` 範圍；`spec.md` profile 規格；M-085 | 理由＝門禁分級必須依實際 Makefile target 依賴，不靠名稱推斷 | 已自對碼＝原樣 Makefile 摘錄：`gate-openspec` 執行 `openspec validate --all --strict --no-interactive`；`gate-docs: gate-zh-hant gate-secrets gate-openspec gate-agents`；`gate-pr: lint test gate-docs` | 請證偽
A-3 | 結論＝提案探針只使用暫存探針目錄、本機 loopback 與唯讀 Docker 狀態查詢，僅輸出固定狀態、不輸出使用者路徑或環境值 | 稿內落點＝`design.md` D4、D5、D6 及探針證據；`proposal.md` 探針段 | 理由＝修正前次只用 PATH 探針不足以驗證工作流角色的缺口 | 已自對碼＝原樣輸出：`dev.uv_cache=UNWRITABLE`、`dev.docker_daemon=UNAVAILABLE`、`dev.ollama_launcher=UNREADABLE`、`gate_pr.openspec=MISSING`、`tempfile_write_cleanup=PASS` | 請證偽

## 3 上輪藥方落點
Ollama 為 `make dev` 必要條件 → `604b29d`：proposal、design D2、spec、M-085；原樣程式摘錄顯示 `prepare()` 驗證服務，probe 回報 `UNSAFE`。
後備啟動器及 OpenSpec 呼叫鏈證據不足 → `62b4dce`：design Ollama resolver／launcher 摘錄與 `gate-pr → gate-docs → gate-openspec` Makefile 摘錄；探針將後備路徑權限錯誤輸出為 `UNREADABLE`。
`git grep -n -E 'Ollama.*(評估門禁專用|一般全棧|不列.*必要)|一般全棧.*Ollama|Ollama.*只.*評估' -- :/` → 歷史卡 `docs/cards/dev-ollama-startup.md:8` 記錄卡片實作前狀態；其餘命中為首輪派單歷史，均不作現行依賴規則。

## 4 有意不改
`docs/cards/dev-ollama-startup.md:8`｜實作前需求背景，後文已有 2026-10-11 啟動實作結果；保留歷史時點。
首輪與前次評審派單／回報｜保留各輪原始結論，不回寫歷史報告。

## 5 未決呈裁
無。

## 6 退出條件
本輪放行判據＝後備啟動器路徑與呼叫關係可由程式摘錄核實；`gate-pr` 對 OpenSpec CLI 的呼叫鏈完整；0 阻斷、0 重要問題。
本輪僅定點回驗已開方項，不新增提案全卡掃輪次。

## 7 返回格式
按技能格式回報一句話結論；發現逐條列哪兒／錯誤／後果／修法／指令與原樣輸出；指出外包檢查與查閱檔案；末行 `CLEARED` 或 `NOT CLEARED(nB/nM/nm)`。

## 8 預算
讀取面＝`git diff 604b29d 62b4dce`、前次 `proposal-recheck-arch.review-arch.md`、指定字面量 `git grep` 全集
返回長度＝8–20 行
續用還是新起＝續用原架構通道，僅驗前次證據修補
