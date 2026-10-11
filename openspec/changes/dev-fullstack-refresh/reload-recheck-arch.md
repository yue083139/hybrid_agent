## 0 抬頭
評審對象＝dev-fullstack-refresh v0.1 D1 訂正，四件套版本同步。基線＝e0a5044；本輪 commit＝e0a5044..HEAD；通道＝原架構回驗；知識時點＝2026-10-11。禁改真實工作樹、禁讀憑證與真 .env、禁呼叫雲端。
## 1 範圍
本輪＝定點，真棧證偽原 --reload 後的 D1 訂正，不是新一輪全卡掃；至今全卡掃＝1。
## 2 斷言清單
A-1 | 結論＝D1 改為關閉原完整程序樹後再開新 gateway 並重新驗證核心端點，無 console 訊號相容性依賴 | 稿內落點＝design.md:18「D1」 | 理由＝原方案實作失效，避免假綠 | 已自對碼＝原 backend_worker_changed:false；修復 37 passed, 1 skipped in 7.08s | 請證偽
A-2 | 結論＝檔案新增／移除及 mtime 變動重啟，但後端提前退出仍退出全棧 | 稿內落點＝design.md:18「D1」、design.md:20「D3」 | 理由＝修復保持原生命週期斷言 | 已自對碼＝37 passed, 1 skipped in 7.08s，old_closed 在第二次 spawn 前 | 請證偽
## 3 上輪藥方落點
非外部藥方：主會話真棧證偽原 D1，證據見 verification.md「真棧訂正」。落點 ops/dev.py GatewayReloader 與 test_dev_fullstack.py；請獨立 git grep -n -e GatewayReloader -e source_state -- :/ 求差集。
## 4 有意不改
原 proposal-dispatch 及實作第一次回報保留歷史；正式 .env、分類、出境、憑證與契約不改，無倉外記憶檔。
## 5 未決呈裁
無技術未決；Gemini 上游 429 非本次啟動修復，仍回報紅，不改供應商行為。
## 6 退出條件
定點訂正 0 阻斷、0 重要產品錯；不重開整卡取捨；輪次上限後只認淨回歸、修復失效或假綠。
## 7 返回格式
一句話結論，每項五行位置／錯誤／後果／修法／指令與輸出，列外包檢查與查閱檔案，末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。不要派子代理。
## 8 預算
只讀 e0a5044..HEAD diff、D1 與引用差集；≤20 行；原通道新起隔離回驗。
