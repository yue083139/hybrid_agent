## 0 抬頭
評審對象＝chat-history-persistence @ v0.2；四件套同版，原架構通道藥方回驗。
基線＝dev 3eaa06231c228782396b010ac355fc415c3d591e；上輪受評 18a8921，本輪 commit＝18a8921..HEAD，自己 git show。通道＝架構。禁改真實工作樹；禁真雲端 API，僅隔離合成實驗。知識時點＝2026-10-10。

## 1 範圍
定點：僅原通道兩項藥方及淨回歸，不再全卡掃。此前 2 次全卡掃，S 檔上限已達。

## 2 斷言清單
A-1 | 結論＝新增前只讀驗全部既存 envelope，錯金鑰／損毀拒絕且不寫序號或密文 | 稿內落點＝design.md「儲存、金鑰與部署」；services/gateway/src/hybrid_gateway/history.py:130 create | 理由＝不能混入另一金鑰密文破壞列表 | 已自對碼＝負例修復前 3 failed；修復後 Store/API 31 passed | 請證偽
A-2 | 結論＝completed 回放先同密文 CAS 寫入及 WAITAOF，revision 不變、不得重新生成；再確認故障仍拒絕 | 稿內落點＝design.md「請求狀態與重試」第 1 點；services/gateway/src/hybrid_gateway/history.py:199 reserve completed | 理由＝可讀不等於耐久確認 | 已自對碼＝Store/API 31 passed；重試確認故障的 API 負例維持雲端 calls=1，恢復後同結果成功 | 請證偽

## 3 上輪藥方落點
implementation-dispatch-arch.review-arch.md 發現一 → history.py create、test_conversations.py test_create_refuses_unreadable_existing_store、test_conversation_api.py test_wrong_key_create_cannot_contaminate_existing_history。發現二 → history.py reserve、test_completed_replay_requires_fresh_durability_ack、test_completed_replay_ack_failure_preserves_result_without_regeneration。自證永久負例先紅後綠見 verification.md。自行 git grep -n -e "async def create" -e "found.status" -e "completed 回" -- :/ 求差集。實際 .env 與記憶檔未改。

## 4 有意不改
原 review／dispatch 保存受評快照；契約無須變更，修復遵守既有保存承諾。分類模型與 gate-eval 不改。

## 5 未決呈裁
無技術未決；gate-eval 因本機模型列表空而紅 | 我傾向保留紅燈不合入 | 阻塞合入；負責人終審待回報。評審不代裁。

## 6 退出條件
兩項原藥方全部閉環，0 同病殘留／淨回歸／假綠。上限後其他新發現進 followup。

## 7 返回格式
一句話結論；每項哪兒 file:line／什麼錯／具體後果／怎麼修／證據；列外包檢查及查閱檔案；末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。不要派子代理。

## 8 預算
讀取 git diff 18a8921 HEAD、原架構回報、§3 全集及新永久負例，不讀全卡；最多 20 行，新起原通道定點回驗隔離會話。
