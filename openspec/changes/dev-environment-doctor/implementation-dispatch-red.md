## 0 抬頭
評審對象＝本卡 `ops/doctor.py`、`ops/dev.py`、`Makefile`、相關測試與 `tasks.md` @ implementation v0.1；矩陣 M-085
基線＝dev 804c7a9b5e7d757f65e0e57b09b2a6bcf4544e42；本輪 commit 範圍＝`5890745..HEAD`（請自行 `git show`）
通道＝紅隊；禁改工作樹；禁跑呼叫雲端 API 或需真金鑰的指令
知識時點＝2026-12-04

## 1 範圍
本輪＝B 檔實作 diff 對抗檢查，聚焦本機查詢邊界與資料保護、阻塞順序須早於建置／子程序、profile 依賴不得假綠
本卡至今全卡掃次數＝1（提案架構通道已完成全卡掃）

## 2 斷言清單
A-1 | 結論＝`make dev` 在前端建置及任何產品程序前執行 `dev` profile；失敗時非 0 離開，gate 目標未改寫退出碼 | 稿內落點＝`Makefile` 的 `dev` 目標、`ops/dev.py` `main()`、`ops/tests/test_dev.py` 前置失敗測試 | 理由＝已知必要條件失敗時不得留下部分啟動服務 | 已自對碼＝測試輸出 `47 passed`；Makefile `dev` 目標先執行 `python ops/doctor.py dev` | 請證偽
A-2 | 結論＝profile 依賴分流，OpenSpec 缺失只阻塞 `gate-pr`；Ollama 不安全阻塞 `dev`／`gate-eval` | 稿內落點＝`ops/doctor.py` `items_for()`、`check_item()`、`ops/tests/test_doctor.py` | 理由＝不能把工作流局部缺依賴誤報成全部工作流通過 | 已自對碼＝測試輸出 `47 passed`，含 `test_profiles_keep_openspec_out_of_dev` 與 `test_unsafe_ollama_blocks_relevant_profile` | 請證偽
A-3 | 結論＝診斷對 Ollama 僅發 loopback `/api/status` GET、Docker 僅執行狀態查詢，所有錯誤輸出固定提示，不輸出環境值或原始例外 | 稿內落點＝`ops/doctor.py` `ollama_status()`、`check_item()`、`run_profile()`、`ops/tests/test_doctor.py` | 理由＝環境診斷不得引入出境或資料洩漏，也不可把不可驗證狀態標綠 | 已自對碼＝測試輸出 `47 passed`，含非本機 URL 拒絕與無效 Redis 設定固定訊息負例 | 請證偽
A-4 | 結論＝暫存目錄、uv 快取寫入性及 Python 查找只建立／清理本次探針位置，不建立持久 cache 探針資料 | 稿內落點＝`ops/doctor.py` `check_temp_directory()`、`check_writable()`、`python_312_available()` | 理由＝diagnostic MUST 唯讀且不留檔案 | 已自對碼＝測試輸出 `47 passed`，含 tempfile 清理與 uv 暫存快取清理斷言 | 請證偽

## 3 上輪藥方落點
提案回驗後備啟動器可讀性缺口 → `5890745`，probe 實際開檔讀 1 byte；架構回驗 `proposal-recheck3-arch.review-arch.md` 末行 `CLEARED`。
本輪為實作首輪，無實作修復藥方。

## 4 有意不改
`gate-eval`、`gate-openspec` 命令與退出碼｜診斷只提供旁路狀態，不改真實門禁結果。
Ollama 模型載入及分類品質｜doctor 僅檢查安全服務端點／啟動器讀取性，既有流程負責預熱與驗證。

## 5 未決呈裁
無。

## 6 退出條件
本輪放行判據＝沒有產品行為錯誤、安全問題或契約違背；每條可證偽斷言有 diff 落點；診斷阻塞能在啟動任何產品程序前停止。
B 檔實作評審一輪；修復由本紅隊通道定點回驗。

## 7 返回格式
依技能格式回報一句話結論；逐條列哪兒／錯誤／後果／修法／指令與原樣輸出；指出外包檢查及查閱檔案；末行 `CLEARED` 或 `NOT CLEARED(nB/nM/nm)`。

## 8 預算
讀取面＝`git diff 5890745 HEAD`、本派單第 3 節、實作涉及的 `Makefile`／啟動與 profile 檢查程式／相關測試
返回長度＝8–20 行
續用還是新起＝新起紅隊通道；實作與提案評審立場分開
