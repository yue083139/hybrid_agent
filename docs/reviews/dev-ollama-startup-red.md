## 0 抬頭
評審對象＝docs/cards/dev-ollama-startup.md @ v0.1 與 ops 啟動 diff。
基線＝dev 3eaa062；堆疊依賴＝secure-key-persistence 0674636；本輪 commit＝d9a87b1..HEAD，請自行 git diff。
通道＝對抗；約束＝禁改真實工作樹，禁雲端 API、正式憑證與資料，只可隔離合成測試。
知識時點＝2026-10-11。

## 1 範圍
本輪＝C 檔定點：僅 Makefile、ops/dev.py、test_dev.py、操作文件、合成預覽夾具與卡說明的 diff；不重審堆疊 S 卡。
本卡至今全卡掃次數＝0；C 檔只掃實作 diff，無四件套要求，不擴大全卡。

## 2 斷言清單
A-1 | 結論＝啟動新本機 Ollama，合格既有服務沿用，不合格拒絕 | 稿內落點＝docs/cards/dev-ollama-startup.md「實作說明」第 2 項、ops/dev.py Bootstrap.start／prepare | 理由＝維運自動化仍遵守既有本地模型判據 | 已自對碼＝16 passed in 0.51s，覆蓋非本機端點、cloud／remote、owned 新服務及逾時重試 | 請證偽
A-2 | 結論＝缺模型才下載，空請求預載後沿用既有 warmup，故障不啟動 gateway | 稿內落點＝卡「實作說明」第 3～5 項、ops/dev.py pull／prepare／main | 理由＝解決缺模型及冷啟動而不改分類時限或模型 | 已自對碼＝16 passed，下載、載入、分類故障全拒絕；gateway 整體 521 passed, 1 skipped | 請證偽
A-3 | 結論＝退出只清理本次建立的程序樹，保留沿用服務與下載檔 | 稿內落點＝卡「實作說明」第 6 項、ops/dev.py close／stop_owned_process | 理由＝開發服務不得誤關其他程序；模型 runner 與 reload 要一起收尾 | 已自對碼＝16 passed，owned tree 固定 PID／群組驗收；非零 gateway 退出碼保留 | 請證偽
A-4 | 結論＝合成 server page fixture 不讀正式 OS 金鑰、庫、Redis，不呼叫雲端 | 稿內落點＝卡「有意不改」、probes/dev_startup_preview.py HOOK／MemoryKeys／main | 理由＝負責人頁面驗收使用專用資料而保留真 Ollama | 已自對碼＝夾具首次 Redis 64mb 被產品拒絕，改為產品 256mb；父子程序皆傳同一合成環境與 hook；無正式 .env 修改 | 請證偽

## 3 上輪藥方落點
無。作者真啟動先發現 owned Ollama TCP 已連線但版本 HTTP 短暫 ReadTimeout；start 限 60 秒重試，新增永久負例。16 passed in 0.51s。第一輪 gate-pr gateway 521 passed／ops 112 passed／web 61 passed，zh-hant 文案紅已訂正，重跑中，不冒認全綠。
請獨立 git grep -n -e Bootstrap -e stop_owned_process -e 'make dev' -- :/ 求差集；正式 .env 點名不改、不讀、不輸出，無倉外記憶檔修改。

## 4 有意不改
ops/gate_zh_hant.py 字表中的簡體字是門禁資料，保留；CLAUDE.md／AGENTS.md「起 gateway」仍屬實，不改治理規範；所有歷史資料與其他卡、gateway 分類邏輯、HTTP 契約及憑證保管不改。

## 5 未決呈裁
無技術未決。gate-eval 分類品質紅項不在本卡口徑中放寬；本卡只修服務／下載／預載就緒。負責人 server page 尚待實測。

## 6 退出條件
放行＝零產品行為／安全／契約阻斷，重要問題明確修復；覆蓋與文案漂移 followup 不阻塞。C 檔實作對抗一輪，原開方只定點回驗，禁止擴大全卡。

## 7 返回格式
一句話結論；發現五行：哪兒／什麼錯／具體後果／怎麼修／指令與原樣輸出。附外包檢查、查閱檔案與未實跑限制；末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。

## 8 預算
讀取面＝git diff d9a87b1 HEAD 與被訂正字面量全集，僅本卡 diff 和必要接線；不要啟動、停止或下載真 Ollama，不碰已運行驗收服務。
返回長度＝20 行上限；新起隔離對抗會話。
