## 0 抬頭
評審對象＝secure-key-persistence 四件套 @ v0.2、ADR-0004。上輪受評 34c273b；本輪 commit＝34c273b..HEAD，自己 git show；基線 dev 3eaa06231c228782396b010ac355fc415c3d591e。通道＝架構，原通道定點回驗；禁改真實工作樹、禁真雲端 API、禁碰正式 OS 金鑰；合成鎖探針不讀憑證。知識時點＝2026-10-11。

## 1 範圍
定點：只核 v0.2 D5／跨資料根共用主密鑰互斥及相應方案淨回歸，不新掃全卡。此前 1 次全卡掃，S 檔提案原通道回驗。

## 2 斷言清單
A-1 | 結論＝主密鑰與服務生命週期共用固定 OS 使用者 profile 鎖，不依資料根 override，生成與 read-back 都在鎖內 | 稿內落點＝design.md:21「D5」、specs/secure-key-persistence/spec.md「不同資料根同時初始化」 | 理由＝被修改的 OS 憑證名稱是跨根共享資源 | 已自對碼＝other_data_root_cannot_initialize_concurrently=true、kill_releases_lock=true、passed=true、cleanup=passed；split-lock 變異 passed=false、exit=1 | 請證偽
A-2 | 結論＝正常 gateway 同樣持鎖整個 lifespan，初始化與移轉不能越過停寫檢查後的新啟動競態；只准一個本機新版 gateway | 稿內落點＝design.md:21「D5」、:32「多個新版工作樹」、tasks.md:12「1.2」 | 理由＝以明定單服務取捨換完整互斥，舊版程序另核對停寫 | 已自對碼＝kill_releases_lock=true；角色同用一把鎖，產品驗收仍 uncovered，不冒認實作完成 | 請證偽

## 3 上輪藥方落點
原架構發現資料根 lock 無法護 shared OS key → design D5／Risks、ADR、secure-key-persistence spec、tasks1.2、key_lifecycle_lock_probe.py 正／split-lock 負例。原紅隊放行後作者補正同一狹窄決策，由紅隊只核此 diff 淨回歸；不重開 full scan。自行 git grep -n -e "資料根 lock" -e "生命週期鎖" -e "key-lifecycle.lock" -- :/ 求差集；歷史 v0.1 dispatch/review 保留快照，真實 .env／記憶檔未改。

## 4 有意不改
契約、產品、原資料與 OS 正式憑證不改；歷史 v0.1 回報與其他卡不改。M-077～M-080 保持 uncovered。

## 5 未決呈裁
無技術未決；我傾向批准 v0.2 明確方案 | 負責人批准及前卡合入前阻塞產品實作 | 評審不代裁。

## 6 退出條件
0 原藥方殘留／淨回歸／假綠，不新全卡掃。S 檔硬上限沿 CLAUDE.md，其他新增覆蓋／文件建議列 followup。

## 7 返回格式
一句話結論；發現 file:line／錯誤／後果／藥方／實跑證據；列外包檢查與查閱檔案；末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。不派子代理。

## 8 預算
git diff 34c273b HEAD、原通道回報、§3 全集及鎖探針；不再讀四件套全文，最多 20 行；新起同通道定點隔離回驗。
