## 0 抬頭

評審對象＝`proposal.md`、`design.md`、`specs/cloud-model-selection/spec.md`、`tasks.md` @ v0.2（四件套版本一致）
基線＝`dev` `3b330afc7a59d47877cd3c434b1c6f5463e47d6e`；本輪 commit＝`2a16a80..1967544`（評審員自行 `git show`）
通道＝紅隊；不告知輪次、不告知其他通道結論
約束＝禁改工作樹；禁跑會呼叫雲端 API 或需要真金鑰的指令（門禁由主 agent 統一真跑並附輸出）
知識時點＝2026-10-07

## 1 範圍

本輪＝定點：僅 `2a16a80..46961c9` 的實作 diff、實作測試及其對已批准契約的遵循。
本卡至今全卡掃次數＝1（提案輪已全卡掃；本輪為 S 檔實作輪）。

## 2 斷言清單

A-1 | 結論＝未帶推理強度的舊請求仍維持原語意；帶 effort 的請求僅接受精確策展模型與 medium | 稿內落點＝`contract-delta.md:62`「錯廠商、封存模型或不支援強度組合拒絕」及 `services/gateway/src/hybrid_gateway/models.py:40` | 理由＝不讓任意模型／參數組合進入雲端轉接器 | 已自對碼＝`434 passed in 31.71s`；`test_model_selection.py` 覆蓋 Ollama 與 high 拒絕 | 請證偽
A-2 | 結論＝未策展模型只能列其他且不得宣稱強度支援 | 稿內落點＝`contract-delta.md:54`「未策展模型回傳 tier: other、空支援集合及 null 預設」及 `services/gateway/src/hybrid_gateway/egress.py:24` | 理由＝能力資訊由 gateway 單一來源提供 | 已自對碼＝`ops/tests` 為 `92 passed in 13.97s`；產品清單三家各一個正確主力 | 請證偽
A-3 | 結論＝各家 effort 映射只在 egress 呼叫且保留搜尋參數 | 稿內落點＝`services/gateway/src/hybrid_gateway/providers.py:488`、`services/gateway/src/hybrid_gateway/egress.py:85` | 理由＝供應商參數語意不同，避免前端直接透傳 | 已自對碼＝gateway `434 passed in 31.71s`，Web `50 passed`；更新後全量門禁待跑 | 請證偽
A-4 | 結論＝模型清單與聊天拒絕回應不暴露使用者內容或金鑰 | 稿內落點＝`contract-delta.md:65`「拒絕回應不回顯欄位值、上游錯誤或金鑰」及 `services/gateway/src/hybrid_gateway/app.py:80` | 理由＝模型欄位經過不可信客戶端與供應商邊界 | 已自對碼＝`gate-secrets: 0 findings`；gateway／ops 測試均通過 | 請證偽

## 3 上輪藥方落點

提案輪回驗藥方已由原通道記錄於 `proposal-review.review-red.md`；本輪無實作輪上輪藥方，無。

## 4 有意不改

`openspec/changes/cloud-model-tiers/verification.md` 本輪產品真棧證據仍有未提交更新；評審基準限於 commit `46961c9`，後續證據變更與本輪實作 diff 分開核對。

## 5 未決呈裁

無。負責人 Web 操作驗收及封存模型本次 usage／成本觀測依 tasks 3.1 保持待完成，非本輪程式碼評審的放行條件。

## 6 退出條件

本輪放行判據＝0 阻斷；所有重要行為、安全及契約發現均有實作落點並由主 agent 回驗。S 檔評審輪次上限為提案一輪＋實作一輪；觸頂後僅淨回歸、使原修復失效或假綠掩蓋原病可阻塞。

## 7 返回格式

一句話結論；每條發現五行：哪兒（file:line）／什麼錯／具體後果／怎麼修／證據（指令 → 輸出）；附外包檢查與我查閱的檔案；末行 `CLEARED` / `NOT CLEARED(nB/nM/nm)`。

## 8 預算

讀取面＝定點：`git diff 2a16a80 1967544`、本派單、提案輪回報及本輪改動；不得重開已閉環的設計取捨。
返回長度＝20 行上限。
續用還是新起＝新起隔離會話；避免作者自評。
