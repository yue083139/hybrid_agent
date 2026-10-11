## 0 抬頭
評審對象＝dev-fullstack-refresh v0.1 原開方位元碼修復；基線＝970b87f；本輪 commit＝970b87f..HEAD；通道＝原對抗回驗；知識時點＝2026-10-11。禁改真實工作樹、禁讀真 .env／憑證、禁呼叫雲端。
## 1 範圍
本輪＝定點，僅上一通道發現的同秒等長舊位元碼藥方落點，不派新整卡評審；至今全卡掃＝1。
## 2 斷言清單
A-1 | 結論＝每次 gateway 啟動用 -B 加獨立 UUID pycache_prefix，不讀舊快取且不建立新的位元碼檔案 | 稿內落點＝design.md:18「D1」 | 理由＝修復原開方證明的假綠 | 已自對碼＝先紅 assert old==new，1 failed, 18 deselected in 0.84s | 請證偽
## 3 上輪藥方落點
同秒等長舊快取 → ops/dev.py GatewayReloader.start 與 ops/tests/test_dev_fullstack.py test_same_second_same_size_edit_does_not_load_stale_bytecode；請 git grep -n -e pycache_prefix -e same_second -- :/ 求引用差集。主會話先紅證據見 verification.md 原通道回驗的位元碼修復，修復後 38 passed, 1 skipped in 8.61s。
## 4 有意不改
歷史回報與派單；正式 .env、金鑰、分類、egress、contracts 不改；無倉外記憶檔。
## 5 未決呈裁
無技術未決；Gemini 429 已歸因上游，固定報紅，不將換 key 或放寬風險作為修法。
## 6 退出條件
開方問題確實修復且無淨回歸／修復失效／假綠，末行 CLEARED；不重掃整卡。
## 7 返回格式
一句話結論，每項五行位置／錯誤／後果／修法／指令與輸出，列外包檢查及查閱檔案；末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。不要派子代理。
## 8 預算
僅讀 970b87f..HEAD 藥方差異、開方回報與引用全集；≤20 行；原通道新起隔離回驗。
