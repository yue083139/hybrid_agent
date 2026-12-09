## 0 抬頭
評審對象＝dev-fullstack-refresh v0.1 Windows 重載修復差異；基線＝e0a5044；本輪 commit＝e0a5044..HEAD；通道＝原對抗回驗；知識時點＝2026-10-11。禁改真實工作樹、禁讀真 .env／憑證、禁呼叫雲端。
## 1 範圍
本輪＝定點，驗原已放行方案被真棧證偽後的修復，不另開新整卡輪次；至今全卡掃＝1。
## 2 斷言清單
A-1 | 結論＝關閉舊 gateway 程序樹才開新程序，重新檢查就緒與安全儲存，不讓原 --reload 假綠 | 稿內落點＝design.md:18「D1」 | 理由＝真棧指出原修復失效 | 已自對碼＝backend_worker_changed:false；37 passed, 1 skipped in 7.08s | 請證偽
A-2 | 結論＝重載 spawn 或就緒失敗仍清理目前 gateway、前端與本次 Ollama，不吞故障 | 稿內落點＝design.md:20「D3」、design.md:22「D5」 | 理由＝保持先前清理承諾 | 已自對碼＝37 passed, 1 skipped in 7.08s | 請證偽
## 3 上輪藥方落點
原對抗回報 CLEARED；主會話真棧另發現原 D1 不生效。落點 ops/dev.py GatewayReloader／source_state 與永久負例，請 git grep -n -e GatewayReloader -e source_state -- :/ 獨立求差集。
## 4 有意不改
歷史回報與派單保留；正式 .env、金鑰、分類、egress、contracts 不改；無倉外記憶檔。
## 5 未決呈裁
無技術未決；真棧重載原樣會由主會話補跑，未完不認綠。Gemini 上游 429 固定報紅。
## 6 退出條件
定點 0 阻斷、0 重要產品問題；上限後只認淨回歸、修復失效或假綠，不重掃整卡。
## 7 返回格式
一句話結論，每項五行位置／錯誤／後果／修法／指令與輸出，列外包檢查與查閱檔案；末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。不要派子代理。
## 8 預算
只讀 e0a5044..HEAD diff、D1 與引用差集；≤20 行；原通道新起隔離回驗。
