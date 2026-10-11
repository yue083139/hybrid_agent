檔位：C（本機維運入口；分類模型、提示詞、閾值、出境與憑證保管均不改）
評審閉環否：待實作 diff 對抗評審。
測試與門禁綠否：定點 14 passed；gate-pr 與真啟動待完成。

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
- [ ] 真 make dev：啟動安全 Ollama、首次下載、模型預載、readyz 200、網頁 200。
- [ ] 重開時沿用模型，不重複下載；記錄耗時。
- [ ] gate-pr、C 檔對抗評審閉環。
- [ ] 負責人 server page 實測及終審。

## 有意不改

分類模型、分類器 30 秒時限、f16 與 16384 判據、contracts/、金鑰持久化及風險路由不改。CLAUDE.md／AGENTS.md 中「起 gateway」仍屬實際結果，不改治理文件；歷史探針及提案記錄保留。現有正式 .env 不修改、不輸出；無倉外記憶檔。
驗收夾具 probes/dev_startup_preview.py 採專用 Redis／profile／雙隨機主密鑰，所有雲端呼叫替換成固定拒絕；Ollama 為真正本地模型。Redis 容量只對齊產品，不存取正式 OS 憑證、庫或原 Redis volume。

新增程序樹清理及 gateway 埠／退出碼驗收後：16 passed in 0.51s。第一輪 gate-pr：gateway 521 passed, 1 skipped in 100.35s；ops 112 passed in 8.09s；web 61 passed；lint／typecheck 綠；gate-zh-hant 因測試文案一個簡體字紅，已列齊引用並訂正，待完整重跑。
