## 0 抬頭
評審對象＝openspec/changes/chat-history-persistence/ 四件套 @ v0.2、已批准契約、ADR-0003 與產品實作。
基線＝dev 3eaa06231c228782396b010ac355fc415c3d591e；本輪 commit＝fd5837c..HEAD，自己 git show。
通道＝紅隊；禁改真實工作樹；禁止真雲端 API；隔離副本可跑合成測試。知識時點＝2026-10-10。

## 1 範圍
本輪全卡掃：四件套＋產品 diff＋現有門禁。本卡此前全卡掃 1 次，此為 S 檔實作末輪。

## 2 斷言清單
A-1 | 結論＝加密 envelope 綁定 ID，CAS 與 reservation 保護冪等及刪除不復活 | 稿內落點＝design.md「儲存、金鑰與部署」「請求狀態與重試」 | 理由＝不確定結果不能再次生成 | 已自對碼＝test_conversations.py 14 passed；產品探針 idempotent_no_regeneration=true、unknown_not_replayed=true | 請證偽
A-2 | 結論＝全部原文逐則及整體最高風險，投影合併再遮罩，任何失敗零出境 | 稿內落點＝design.md「上下文與安全」 | 理由＝JSON 跳脫不丟敏感片段，助手歷史同樣判定 | 已自對碼＝test_conversation_egress.py 8 passed；assistant_history_remasked=true | 請證偽
A-3 | 結論＝專用連線 WAITAOF 確認，reservation、started、completed 各保存後才往下 | 稿內落點＝design.md「請求狀態與重試」 | 理由＝保存未知不能視為成功 | 已自對碼＝test_history_redis.py 5 passed；started_unacknowledged_zero_cloud=true | 請證偽
A-4 | 結論＝UI 各會話草稿、模型與延遲回答隔離，未知結果須明確新 ID 重試 | 稿內落點＝design.md D9、「請求狀態與重試」第 6 點 | 理由＝切換不能混入別的會話 | 已自對碼＝Conversations.test.tsx 6 passed；全 web 60 passed；負責人「桌面與窄版操作正常」 | 請證偽
A-5 | 結論＝新 API 遵循批准契約、來源防護、JSON media、no-store 與 no-echo | 稿內落點＝contract-delta.md、design.md「上下文與安全」 | 理由＝持久明文只在本機可信入口 | 已自對碼＝test_conversation_api.py 12 passed | 請證偽
A-6 | 結論＝缺失金鑰不重建，受管備份保留 7 天，顯式冷備份可還原 | 稿內落點＝design.md「備份、刪除與回滾」 | 理由＝故障不可默默清空或替換 | 已自對碼＝test_history_ops.py 6 passed；production_cold_backup=true、production_backup_restore=true | 請證偽

## 3 上輪藥方落點
原提案 JSON 整體 SAFE 降級與敏感片段遺失 → conversation_context.py prepare／投影遮罩，永久 test_conversation_egress.py；cloud-providers 單則限制 → 正式 cloud-providers spec 會話例外。原通道提案回驗實錄在 proposal-recheck-*.review-*.md，本輪只核產品落地。自行 git grep -n aggregate.masked -- :/ 及 git grep -n 只有當則message出境 -- :/ 求差集。自證輸出見 §2、verification.md；.env 實際檔與記憶檔未改。

## 4 有意不改
歷史派單、review、archive：保留當時快照。原 /v1/chat 與分類模型：本卡不改。gate-eval：基線及本卡同樣 warmup_not_ready，保留紅燈，未沿用前卡豁免。正式 M-073～M-076 覆蓋狀態待全量門禁全綠才更新。

## 5 未決呈裁
無技術未決。全量 gate-eval 紅 | 我傾向維持 fail-closed、不合入 | 阻塞合入，呈負責人；不交評審代裁。負責人實作終審待完整回報，阻塞合入。

## 6 退出條件
0 產品行為錯、安全漏洞、契約違背。覆蓋窄、文件漂移與判據嚴度進 followup，不阻塞。輪次按 CLAUDE.md，末輪後僅淨回歸、使原修復失效、假綠掩蓋原病可阻塞；原開方回驗只核藥方不再全卡掃。

## 7 返回格式
一句話結論；每項五行：哪兒 file:line／什麼錯／具體後果／怎麼修／證據（指令→輸出）。列外包檢查與查閱檔案；末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。不要派子代理。

## 8 預算
讀取四件套、git diff fd5837c HEAD、contracts/openapi.yaml、gateway/web 新實作與永久負例、產品探針及部署文件；返回最多 60 行。新起獨立隔離會話。
