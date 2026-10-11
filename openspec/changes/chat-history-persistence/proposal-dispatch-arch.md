## 0 抬頭
評審對象＝openspec/changes/chat-history-persistence/（proposal、design、tasks、specs）、contract-delta.md／yaml、docs/decisions/ADR-0003-history-persistence.md @ v0.1；各四件版本一致。
基線＝dev 3eaa06231c228782396b010ac355fc415c3d591e；本輪 commit＝3eaa06231c228782396b010ac355fc415c3d591e..HEAD，自己 git show。
通道＝架構；禁改真實工作樹；禁呼叫雲端 API；只讀稿並用合成資料檢查，門禁由主 agent 真跑。
知識時點＝2026-10-10。

## 1 範圍
本輪＝全卡掃：四件套、ADR、精確契約草案、探針及門禁腳本現狀。這是產品實作前提案評審，不把未實作當作產品缺陷；檢查寫定方案會產生的安全／契約／行為錯。
本卡至今完整全卡掃次數＝0；歷史 verification 只有同源條款定點修稿，不是整卡 S 評審。

## 2 斷言清單
A-15 | 結論＝D4 每會話一個密文 key、revision 與 request_id；CAS 比對原密文後只更新單 key | 稿內落點＝openspec/changes/chat-history-persistence/design.md:16 | 理由＝屬取捨：避免 Redis Lua 多命令沒有回滾造成部分訊息／索引成功；代價是重寫整份會話與列表解密。 | 已自對碼＝； D4 每會話一個密文 key、revision 與 request_id；CAS 比對原密文後只更新單 key ； 屬取捨：避免 Redis Lua 多命令沒有回滾造成部分訊息／索引成功；代價是重寫整份會話與列表解密。 ； | 請證偽
A-16 | 結論＝D5 成功結果保存且耐久確認後才回覆；生成前先耐久保存 reservation 與 started 標記；結果未知不自動重送 | 稿內落點＝openspec/changes/chat-history-persistence/design.md:17 | 理由＝屬取捨：HTTP／SDK 無法保證外部生成 exactly-once；代價是 crash 後部分請求須人工重試新 request_id。 | 已自對碼＝； D5 成功結果保存且耐久確認後才回覆；生成前先耐久保存 reservation 與 started 標記；結果未知不自動重送 ； 屬取捨：HTTP／SDK 無法保證外部生成 exactly-once；代價是 crash 後部分請求須人工重試新 request_id。 ； | 請證偽
A-17 | 結論＝D6 只取最近最多 8 個完整 completed 輪次，包含當則與角色 JSON framing 最多 12,000 Unicode 碼位；較舊資料仍可看 | 稿內落點＝openspec/changes/chat-history-persistence/design.md:18 | 理由＝屬取捨：沿用目前 classify 輸入上限；不以未知 tokenizer 推估 token，也不偷偷摘要。 | 已自對碼＝； D6 只取最近最多 8 個完整 completed 輪次，包含當則與角色 JSON framing 最多 12,000 Unicode 碼位；較舊資料仍可看 ； 屬取捨：沿用目前 classify 輸入上限；不以未知 tokenizer 推估 token，也不偷偷摘要。 ； | 請證偽
A-18 | 結論＝D7 每則重新 classify，再 classify 完整原文角色 JSON；全體通過後只經 egress.dispatch 送 aggregate.masked | 稿內落點＝openspec/changes/chat-history-persistence/design.md:19 | 理由＝屬取捨：兩層檢查增加分類成本；全域映射解決跨輪占位符碰撞，完整上下文再檢查跨則組合風險。任何環節失敗均零出境。 | 已自對碼＝； D7 每則重新 classify，再 classify 完整原文角色 JSON；全體通過後只經 egress.dispatch 送 aggregate.masked ； 屬取捨：兩層檢查增加分類成本；全域映射解決跨輪占位符碰撞，完整上下文再檢查跨則組合風險。任何環節失敗均零出境。 ； | 請證偽
A-19 | 結論＝D8 live 不設 TTL、手動刪除；上限 128 會話／100 輪／每會話 2 MiB；受管備份 7 天 | 稿內落點＝openspec/changes/chat-history-persistence/design.md:20 | 理由＝屬取捨：限制容量，避免 noeviction 下默默丟歷史；刪除不等於宿主機／SSD 物理抹除。 | 已自對碼＝； D8 live 不設 TTL、手動刪除；上限 128 會話／100 輪／每會話 2 MiB；受管備份 7 天 ； 屬取捨：限制容量，避免 noeviction 下默默丟歷史；刪除不等於宿主機／SSD 物理抹除。 ； | 請證偽
A-20 | 結論＝D9 會話側欄、模型設定及草稿按 ID；回答完成只更新原會話；不生成雲端標題 | 稿內落點＝openspec/changes/chat-history-persistence/design.md:21 | 理由＝屬取捨：多分頁會收到 revision conflict；UI 先重讀再要求重新送出，不覆寫另一會話。 | 已自對碼＝； D9 會話側欄、模型設定及草稿按 ID；回答完成只更新原會話；不生成雲端標題 ； 屬取捨：多分頁會收到 revision conflict；UI 先重讀再要求重新送出，不覆寫另一會話。 ； | 請證偽

## 3 上輪藥方落點
歷史定點修稿已存在基線：新增會話路徑須經 egress、原 /v1/chat 留單則；本稿延續此約束，精確契約與 web-console delta 明定瀏覽器不保存訊息。自行 git grep -n '單則' -- :/ 及 git grep -n '分頁' -- :/ 求引用全集。此次沒有本通道其他藥方。沒有改 .env 或記憶檔。

## 4 有意不改
contracts/openapi.yaml、正式主規格、apps/web/CLAUDE.md、gateway／web 產品碼：契約草案與 ADR 尚待負責人批准，禁止先改。既有 web-console 卡驗收實錄保留，新增 delta 限定原單則流程與新會話流程。前卡 gate-eval 放行不沿用本卡。

## 5 未決呈裁
無技術未決；我傾向批准此 v0.1 精確契約及 ADR，負責人批准前阻塞產品實作。評審員只核方案自洽，不能代替批准。

## 6 退出條件
0 阻斷、重要產品行為／安全／契約問題全部在稿中消除。判據覆蓋窄／文件漂移作 followup，不阻塞。輪次上限遵循根 CLAUDE.md S 檔；觸頂後只有淨回歸、使原修復失效、假綠掩蓋原病可阻塞，其餘 followup。

## 7 返回格式
一句話結論，每條發現五行：哪兒 file:line／什麼錯／具體後果／怎麼修／證據（指令與輸出）。檢查 §2 外包問句或無落點；列我查閱的檔案。末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。不要再派子代理。

## 8 預算
讀取面＝四件套＋ADR＋精確契約草案＋探針＋既有風險／出境／門禁實作；返回最多 60 行；新起獨立隔離會話。
