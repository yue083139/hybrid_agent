## 0 抬頭
評審對象＝openspec/changes/dev-fullstack-refresh 四件套 @ v0.1。
基線＝dev f14c65dc2be76bcc41d1302c8a0aa86519259220；本輪 commit＝基線..HEAD，請 git show 原碼與提案。
通道＝架構；約束＝禁改真實工作樹；禁跑雲端 API；知識時點＝2026-10-11。
## 1 範圍
本輪＝全卡掃：四件套、現有 ops/dev.py、Vite 設定與程序管理。至今全卡掃＝0。
## 2 斷言清單
A-1 | 結論＝5173 為 HMR 入口，8000 為啟動時最新 dist 快照 | 稿內落點＝design.md:18「D1」 | 理由＝屬取捨，保持正式靜態入口且增加 Vite | 已自對碼＝hmr_http:200，proxy_http:200 | 請證偽
A-2 | 結論＝代理 Host 改寫但 Origin 保留，僅 gateway 子程序增加固定本機來源 | 稿內落點＝design.md:10「Host 改寫」 | 理由＝維持現有全域保護 | 已自對碼＝host_rewritten:true，origin_preserved:true | 請證偽
A-3 | 結論＝不相容 Redis 失敗，預設埠無服務才啟 compose 並保留 volume | 稿內落點＝design.md:21「D4」 | 理由＝屬取捨，保留持久資料 | 已自對碼＝history-compose.yaml ports:127.0.0.1:16379:6379，restart:unless-stopped | 請證偽
A-4 | 結論＝建置／依賴／埠故障拒絕就緒且清理本次程序，不自動產生憑證或呼叫雲端 | 稿內落點＝design.md:20「D3」、design.md:22「D5」、design.md:23「D6」 | 理由＝屬取捨，故障保留安全邊界 | 已自對碼＝spec 依賴及故障管理包含 failure 清理，tasks 2.3 指定顯式通路驗證 | 請證偽
## 3 上輪藥方落點
無，提案首次評審。
## 4 有意不改
歷史卡與原樣評審實錄的 make dev 描述維持歷史；正式 .env 僅點名，不讀、不輸出、不修改；無倉外記憶檔。
## 5 未決呈裁
無技術未決；產品需求由本次使用者明確提出。真雲端驗收若失敗，固定報紅，不修改風險規則。
## 6 退出條件
0 阻斷、0 重要產品行為／安全／契約問題；其餘 followup。B 檔兩輪各單通道，達上限只允許淨回歸、修復失效、假綠阻塞。
## 7 返回格式
一句話結論；每項哪兒 file:line／什麼錯／後果／怎麼修／證據指令與輸出；列外包檢查與查閱檔案；末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。不要派子代理。
## 8 預算
讀取面＝四件套＋目前 ops/dev.py、process_group.py、vite.config.ts 與驗收矩陣；返回≤50 行；新起隔離會話。
