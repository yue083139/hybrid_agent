## 0 抬頭
評審對象＝openspec/changes/chat-history-persistence/ 四件套、契約草案及 ADR-0003 @ v0.2。歷史派單／回報是 v0.1 快照，有意不改。
基線＝dev 3eaa06231c228782396b010ac355fc415c3d591e；上輪受評 de09b11；本輪 commit＝de09b11..HEAD，自己 git show。
通道＝架構；原通道藥方回驗。禁改真實工作樹、禁呼叫雲端 API；可在隔離副本跑合成負例。
知識時點＝2026-10-10。

## 1 範圍
本輪＝定點：只掃原通道開方落點。不是新一輪整卡評審。本卡已有 1 次全卡掃。

## 2 斷言清單
A-1 | 結論＝保留所有逐則與整體判定的最高風險，敏感 spans 投影合併再全域遮罩，無法確認覆蓋就高危零出境 | 稿內落點＝design.md:19、design.md「上下文與安全」、specs/persistent-conversations/spec.md「跳脫後整體漏判」 | 理由＝修正逐則敏感在 JSON 跳脫後被 SAFE 覆蓋 | 已自對碼＝conversation_context_probe：projected_ids_masked=true、risk_not_downgraded=true、literal_placeholder_preserved=true、json_framing_preserved=true、decoded_restoration=true；6 passed in 0.64s，mask 不處理片段的變異由永久負例證明退出 1 | 請證偽。這是提案原型，不冒充產品接線已驗收。
A-2 | 結論＝OpenAI 單則及分頁記憶體限制限定原入口，新會話重新判定後才經 egress | 稿內落點＝specs/cloud-providers/spec.md:7、specs/cloud-providers/spec.md:21；proposal.md Modified Capabilities | 理由＝避免新入口與 OpenAI 主規格矛盾 | 已自對碼＝新增 cloud-providers MODIFIED 兩條完整 Requirement，包含原入口當則限制及新入口安全例外，store=false、stream=false 保持 | 請證偽。

## 3 上輪藥方落點
本通道回報 proposal-dispatch-arch.review-arch.md：保留逐則最高風險及敏感片段 → design、persistent-conversations、ADR、conversation_context_probe、test_conversation_context_probe；自證輸出見 §2 及 verification.md v0.2。架構原通道另核 cloud-providers delta。
自行 git grep -n 'aggregate.masked' -- :/ 與 git grep -n '只有當則message出境' -- :/ 求差集。歷史派單／review、archive、未批准正式主規格刻意不改；產品 egress 未改，.env／記憶檔未改。

## 4 有意不改
正式 contracts/、正式主規格、gateway／web 產品入口：仍待負責人批准。歷史報告與 archive 是當時實錄，不改寫。

## 5 未決呈裁
無技術未決；我傾向批准 v0.2 精確契約與 ADR；批准前阻塞產品碼，評審不代替批准。

## 6 退出條件
原通道阻斷／重要藥方全部閉環，0 同病殘留／淨回歸。不新增全卡掃；上限按 CLAUDE.md，其他覆蓋或文件漂移進 followup。

## 7 返回格式
一句話結論；每條哪兒 file:line／什麼錯／後果／怎麼修／證據（指令與輸出）；列外包檢查與查閱檔案；末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。不要派子代理。

## 8 預算
git diff de09b11 HEAD＋原通道回報＋§3 搜索全集；定點最多 20 行；新起同通道藥方回驗隔離會話。
