## 0 抬頭
評審對象＝`proposal.md`、`design.md`、`specs/dev-environment-doctor/spec.md`、`tasks.md` @ v0.2；矩陣落點 M-085
基線＝dev 804c7a9b5e7d757f65e0e57b09b2a6bcf4544e42；本輪 commit 範圍＝`b77acdf..604b29d`（請自行 `git show`）
通道＝架構；禁改工作樹；禁跑呼叫雲端 API 或需真金鑰的指令
知識時點＝2026-12-04

## 1 範圍
本輪＝定點回驗首次架構報告的 1 個阻斷及外包檢查指出的證據不足；不重開無關設計
本卡至今全卡掃次數＝1（首次 B 檔提案架構全卡掃已完成）

## 2 斷言清單
A-1 | 結論＝Ollama 是 `make dev` 必要條件；可沿用安全 loopback 服務，否則須有可讀取的本機啟動器；未停用雲端時阻塞 | 稿內落點＝`proposal.md` 決策摘要第 2 行及驗收；`design.md` D2；`spec.md` 唯讀環境診斷 | 理由＝現行 `Bootstrap.prepare()` 檢查雲端狀態、模型並預熱分類器 | 已自對碼＝原樣輸出：`dev.ollama_service=UNSAFE`、`dev.ollama_launcher=MISSING_OR_UNREADABLE`；程式摘錄見 design 的 `ops/dev.py` 啟動順序與 `/api/status` 防線 | 請證偽
A-2 | 結論＝依賴按工作流分級：OpenSpec CLI 缺少只阻塞 `gate-pr`，Ollama 由 `dev`、`gate-eval` 共用必要狀態；診斷不替任何門禁報通過 | 稿內落點＝`proposal.md` 範圍及驗收；`design.md` D1、D3；`spec.md` profile 規格；M-085 | 理由＝`gate-pr` 經 `gate-docs` 呼叫 OpenSpec，而 `make dev` 不呼叫它 | 已自對碼＝原樣 Makefile 摘錄：`gate-pr: lint test gate-docs`、`gate-openspec` 執行 `openspec validate --all --strict --no-interactive`、`gate-eval` 呼叫 `ops/gate_eval.py` | 請證偽
A-3 | 結論＝探針涵蓋 Python tempfile 寫入清理、uv 快取能力、Ollama loopback 安全狀態、Windows 啟動器後備路徑、Redis／Docker 狀態，且輸出不暴露個人路徑 | 稿內落點＝`proposal.md` 探針段；`design.md` D2、D4、D6 及證據段；探針與結果檔 | 理由＝只查 PATH 不足以支撐工具角色與 Windows 啟動前置結論 | 已自對碼＝原樣輸出：`dev.uv_cache=UNWRITABLE`、`dev.uv_python_3_12=AVAILABLE`、`dev.docker_daemon=UNAVAILABLE`、`gate_pr.openspec=MISSING`、`gate_eval.ollama_service=UNSAFE`、`tempfile_write_cleanup=PASS` | 請證偽

## 3 上輪藥方落點
Ollama 分級與目前 `make dev` 矛盾 → `604b29d`：proposal 決策摘要／驗收、design D2 與啟動證據、spec profile 規格、M-085；探針原樣輸出顯示 Ollama `UNSAFE`。
探針只有 PATH／PowerShell 證據 → `604b29d`：新增 Python `tempfile`、uv 查找／快取、loopback `/api/status`、Docker daemon 與 Windows fallback 探測；原樣結果記於 `probes/results/dev-environment-doctor-probe.txt`。
`git grep -n -E 'Ollama.*(評估門禁專用|一般全棧|不列.*必要)|一般全棧.*Ollama|Ollama.*只.*評估' -- :/` → 僅找到 `docs/cards/dev-ollama-startup.md:8` 的提案前狀態敘述及本卡歷史首輪派單；未發現需改的現行規範。

## 4 有意不改
`docs/cards/dev-ollama-startup.md:8`｜記錄該卡實作前的需求背景，後文保留啟動器實作結果；為保留歷史時點，不訂正成目前狀態。
`proposal-dispatch-arch.md` 與首輪評審報告｜保留 v0.1 審查原貌，不改寫歷史斷言。

## 5 未決呈裁
無。

## 6 退出條件
本輪放行判據＝首次阻斷已在四件套及 M-085 一致修正；無新阻斷或重要矛盾；證據支持工作流分類；診斷不會改變系統狀態或門禁結果。
本輪只回驗原阻斷，不增加 B 檔提案全卡掃輪次。

## 7 返回格式
依技能格式回報一句話結論；發現逐條列哪兒／錯誤／後果／修法／指令與原樣輸出；指出外包檢查與查閱檔案；末行 `CLEARED` 或 `NOT CLEARED(nB/nM/nm)`。

## 8 預算
讀取面＝`git diff b77acdf 604b29d`、首輪 `proposal-dispatch-arch.review-arch.md`、上述字面量 `git grep` 全集
返回長度＝8–20 行
續用還是新起＝續用原架構通道，僅驗上一輪阻斷修復
