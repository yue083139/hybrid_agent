## 0 抬頭

評審對象＝`proposal.md`、`design.md`、`specs/cloud-model-selection/spec.md`、`tasks.md` @ v0.2（四件套版本一致）
基線＝`dev` `3b330afc7a59d47877cd3c434b1c6f5463e47d6e`；本輪 commit＝`2a16a80..1967544`（評審員自行 `git show`）
通道＝架構；不告知輪次、不告知其他通道結論
約束＝禁改工作樹；禁跑會呼叫雲端 API 或需要真金鑰的指令（門禁由主 agent 統一真跑並附輸出）
知識時點＝2026-10-07

## 1 範圍

本輪＝定點：僅 `2a16a80..46961c9` 的實作 diff、實作測試及其對已批准契約的遵循。
本卡至今全卡掃次數＝1（提案輪已全卡掃；本輪為 S 檔實作輪）。

## 2 斷言清單

A-1 | 結論＝模型 tier 與 effort 能力由 gateway 策展表結合帳號模型清單產生，Web 不按模型名稱推論 | 稿內落點＝`design.md:15`「與帳號模型清單取交集」及 `services/gateway/src/hybrid_gateway/egress.py:24` | 理由＝能力真相集中於 gateway，未知模型保守歸其他 | 已自對碼＝產品模型清單回應三家各有一個主力、其餘皆 other | 請證偽
A-2 | 結論＝後端先拒絕不支援組合，再將已驗證 effort 映射成供應商特定參數 | 稿內落點＝`design.md:17`「gateway 驗證模型與強度組合，再透過 egress 交給轉接器」及 `services/gateway/src/hybrid_gateway/providers.py:488` | 理由＝契約驗證與上游語意轉換分層 | 已自對碼＝`test_model_selection.py` 與 fail-closed 目標共 `41 passed`，全套 gateway `434 passed` | 請證偽
A-3 | 結論＝舊客戶端省略 effort 時不改既有上游請求 | 稿內落點＝`contract-delta.md:48`「省略時維持現有供應商呼叫語意」及 `services/gateway/src/hybrid_gateway/models.py:40` | 理由＝可選欄位維持相容 | 已自對碼＝舊 gateway provider 測試包含未設定 effort 的呼叫，全套 `434 passed` | 請證偽
A-4 | 結論＝Web 保護切廠商競態、展開／收合可及性與 reduced-motion，重載期間只允許以當前 metadata 所含模型送出 | 稿內落點＝`specs/cloud-model-selection/spec.md:11`、`spec.md:17` 及 `apps/web/src/App.tsx:25` | 理由＝頁面呈現只使用 gateway 能力回應，選取狀態有效時才可送出 | 已自對碼＝Web 全套 `50 passed`，ESLint 與 TypeScript 退出碼 0 | 請證偽

## 3 上輪藥方落點

提案輪回驗藥方已由原通道記錄於 `proposal-review.review-arch.md`；本輪無實作輪上輪藥方，無。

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
