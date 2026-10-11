檔位：C（本機維運入口；分類模型、提示詞、閾值、出境與憑證保管均不改）
評審閉環否：原對抗評審 1M／1m 與 POSIX 藥方補正均經原通道定點回驗，末行 CLEARED。
測試與門禁綠否：修正後合併候選 gate-pr 全綠；S 檔共用真模型 gate-eval 完整 180 筆，三項分類品質紅，未冒認全量綠。

# dev-ollama-startup：make dev 一起啟動 Ollama 與預載分類模型

主人：@yue083139。需求來自負責人：將 qwen3:4b 未就緒問題納入 make dev，完成後把實作說明放進卡，重開 server page 驗收。
產品現在需要：目前 make dev 只啟動 gateway，本機缺少模型且 Ollama 雲端仍啟用，readyz 與 gate-eval 都不就緒；每次手動準備容易漏步驟。本卡只自動化維運，不替代分類品質評估。
矩陣落點：無新增行；本卡只改 ops 啟動入口，使用既有 readyz 與分類器驗證判據，固定故障負例位於 ops/tests/test_dev.py。
基線：origin/dev 3eaa062；以 secure-key-persistence 0674636 堆疊最新功能供驗收，依賴兩張卡仍須分別合入 dev；本卡實作 diff 自 d9a87b1 起。

## 實作說明

- Makefile 的 dev 進入原 services/gateway 工作目錄，執行 ops/dev.py，沿用同一份 Settings／環境來源。gateway 埠取 HYBRID_GATEWAY_PORT（預設 8000）。
- 未運行時啟動本機 ollama serve，明確 OLLAMA_NO_CLOUD=1、迴環端點、16384 上下文及 f16 快取；Windows 隱藏背景視窗。沿用已運行服務時先查 cloud.disabled；不合格就拒絕，指引退出 Ollama 應用程式重試，不替使用者終止其他服務。
- 本機模型清單已有設定模型就略過下載；缺少才使用 /api/pull，印固定階段與下載百分比，不輸出回應原文。首次下載會使用網路並保留模型檔。
- /api/show 必須確認本地 GGUF 且沒有 remote_host／remote_model；空 prompt 的 /api/generate 預載，keep_alive=-1、num_ctx=16384，再呼叫既有分類器 warmup 驗證結構化輸出。
- 任一檢查、下載、載入或分類預熱失敗都以非零退出，不啟動 gateway，不換模型、不放寬 gateway 原 30 秒分類逾時。
- Ctrl+C 只清理本次建立的 gateway 程序樹與 Ollama；沿用的既有 Ollama 不關閉，預載模型可透過 ollama stop 明確卸載。程序結束保留下載的模型檔。

官方對標（2026-10-11）：[Ollama FAQ](https://docs.ollama.com/faq) 的停用雲端、空請求預載與 keep_alive；[generate API](https://docs.ollama.com/api/generate) 的 keep_alive 與 options。採官方 API，不改模型選型。

## 驗證紀錄

實作前：/api/version={"version":"0.34.4"}；/api/status={"cloud":{"disabled":false,"source":"none"}}；/api/tags={"models":[]}。
先紅：ops/dev.py 尚無，test_dev.py 收集 FileNotFoundError，1 error in 2.05s，exit=1。
實作定點：13 passed in 2.82s；真啟動發現新建服務已接 TCP 但版本端點短暫 ReadTimeout，原程式過早退出。只對本次建立的服務在 60 秒預算內重試，既有服務逾時不擅自重啟；新增永久負例後 14 passed in 0.41s。
合成 Redis 夾具首次用了 64mb，產品要求 256mb，初始化按規範拒絕；夾具已對齊，未改產品 Redis 判據。失敗次數如實保留，不能認綠。
本機實測重啟前逐一核對 PID 與 Ollama 安裝目錄的 executable，才停止已啟用雲端的應用程式與服務；不修改使用者全域環境變數。

## 驗收與待辦

- [x] 啟動器及 Makefile 接線。
- [x] 永久負例：非本機端點、雲端啟用、遠端模型、下載／預載／分類故障均拒絕；新服務來源與清理、冷啟動逾時重試。
- [x] 真 make dev：啟動安全 Ollama、首次下載、模型預載、readyz 200、網頁 200。
- [x] 重開時沿用模型，不重複下載；記錄耗時。
- [x] gate-pr、C 檔對抗評審閉環。
- [x] 負責人 server page 實測及終審：2026-10-11「沒問題了，開pr合入金鑰持久化和make dev預載模型」。

## 有意不改

分類模型、分類器 30 秒時限、f16 與 16384 判據、contracts/、金鑰持久化及風險路由不改。CLAUDE.md／AGENTS.md 中「起 gateway」仍屬實際結果，不改治理文件；歷史探針及提案記錄保留。現有正式 .env 不修改、不輸出；無倉外記憶檔。
驗收夾具 probes/dev_startup_preview.py 採專用 Redis／profile／雙隨機主密鑰，所有雲端呼叫替換成固定拒絕；Ollama 為真正本地模型。Redis 容量只對齊產品，不存取正式 OS 憑證、庫或原 Redis volume。

新增程序樹清理及 gateway 埠／退出碼驗收後：16 passed in 0.51s。第一輪 gate-pr：gateway 521 passed, 1 skipped in 100.35s；ops 112 passed in 8.09s；web 61 passed；lint／typecheck 綠；gate-zh-hant 因測試文案一個簡體字紅，已列齊引用並訂正，待完整重跑。

第二次完整 gate-pr：gateway 521 passed, 1 skipped in 93.49s；ops 114 passed in 8.15s；web 61 passed；lint、typecheck、文件門禁全綠。此紀錄在下列評審修正之前，不代替修正後門禁。

真 make dev 首次完成下載與預載耗時 1724.42 秒；再次啟動略過下載，33.64 秒就緒。合成驗收頁 http://127.0.0.1:18425，readyz_http=200、page_http=200、cloud_disabled=true、model=qwen3:4b；原樣 JSON 位於 probes/results/2026-10-11-dev-startup-preview.json。負責人已確認通過並授權開 PR 合入。

原對抗評審 NOT CLEARED(0B/1M/1m)：父程序先退出會漏清子程序；合成夾具 DispatchFailure 缺 status。修正：ops/process_group.py 在 Windows 以暫停建立、加入關閉即清理的 Job Object 後恢復執行，POSIX 使用程序群組；cleanup 不再因父程序已退出而跳過。夾具固定回傳 PROVIDER_UNAVAILABLE／503。先紅（缺 process_group 模組；夾具 TypeError）後 19 passed in 9.51s，新增真實父退出／子服務仍監聽／清理後埠關閉與固定 503 永久探針，ruff 通過。原通道只回驗這兩項，禁止擴大全卡。

程序容器對標：[Microsoft Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)，使用非繼承控制代碼及 JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE，保留沿用服務不受本次容器清理影響。

原回驗仍 NOT CLEARED(0B/1M/0m)：POSIX 父程序先退出、子程序忽略 SIGTERM 時，單等父程序造成假清理。無網路 python:3.12 Linux 容器獨立複核原樣：parent_exit=0、child_alive_before_cleanup=true、child_alive_after_cleanup=true、marked_closed=true，exit=1。修正為一般終止後不論父程序狀態皆清理剩餘程序群組；同探針修正後 child_alive_after_cleanup=false，exit=0。Windows 定點 19 passed, 1 skipped in 5.84s；略過項為 POSIX 訊號案例，由真 Linux 探針實跑補足，沒有冒認跨平台全套測試。

原通道最終回驗 CLEARED：獨立 Windows 定點 19 passed, 1 skipped in 5.87s；原碼前後反例 before_red_after_green=true，父逾時、群組已消失及重複清理亦通過。評審副本 Docker 權限拒絕，未實跑 Linux；作者已在無網路 Linux 容器真跑先紅後綠，兩者分開記錄。

最終修正後合併候選（origin/dev 3eaa062＋會話 bacd6e0＋金鑰 0674636＋啟動 70e1cd8）gate-pr 全綠：gateway 521 passed, 1 skipped in 84.42s；ops 117 passed, 1 skipped in 14.05s；web 61 passed；ruff、ESLint、tsc、繁體中文 0、secrets 0、OpenSpec 17 passed、AGENTS 0。Windows 略過 POSIX 訊號項已有真 Linux 探針補足；gateway 原略過項保留既有原因。全量 make gate 已進入 gate-eval，預熱 1: READY，尚不宣稱全量綠。

全量 make gate 最終退出 1：預熱 1: READY、180／180、faults={}；original_sensitive_safe=3、masked_cloud_rate=0.7、residual_exposed=1。短 P95 2.056585 秒、單塊 P95 3.718693 秒。模型未就緒已排除；分類原碼與 origin/dev 差異空，既有品質 issue #15 主人 @yue083139，待負責人裁定是否沿用先前暫放。本卡 C 檔 gate-pr 與評審均綠，堆疊 S 卡仍不都綠，不先合入。原樣結果 eval-20261011T124323Z.jsonl 及 summary.json 入庫。
