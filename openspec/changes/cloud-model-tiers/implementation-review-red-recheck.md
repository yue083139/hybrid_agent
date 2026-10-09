## 0 抬頭

評審對象＝`proposal.md`、`design.md`、`specs/cloud-model-selection/spec.md`、`tasks.md` @ v0.2（四件套版本一致）
基線＝`dev` `3b330afc7a59d47877cd3c434b1c6f5463e47d6e`；回驗 commit＝`46961c9..1967544`（評審員自行 `git show`）
通道＝紅隊回驗；不告知輪次、不告知其他通道結論
約束＝禁改工作樹；禁跑會呼叫雲端 API 或需要真金鑰的指令（門禁由主 agent 統一真跑並附輸出）
知識時點＝2026-10-07

## 1 範圍

本輪＝定點：只驗證首輪重要發現「重載時舊模型漏送 medium」的藥方及其永久測試。
本卡至今全卡掃次數＝1（提案輪已全卡掃；本輪為 S 檔實作輪回驗）。

## 2 斷言清單

A-1 | 結論＝清單重載期間沒有仍在當前 metadata 中的選取模型時，送出必須停用；回應載入後只有模型仍有效才可送出 | 稿內落點＝`apps/web/src/App.tsx:25`「cloudSelectionReady」及 `apps/web/src/App.tsx:111`「disabled」 | 理由＝避免重載窗口把主力請求降級為省略 medium | 已自對碼＝修正前新增測試 `1 failed, 3 passed`；修正後 ModelSelection `4 passed`、全 Web `50 passed` | 請證偽
A-2 | 結論＝永久回歸測試覆蓋重載期間停用與完成載入後恢復 | 稿內落點＝`apps/web/src/ModelSelection.test.tsx:52`「重載期間不得以舊選項省略 medium 送出」 | 理由＝原缺口須由測試守住 | 已自對碼＝測試從紅轉綠；ESLint、TypeScript 退出碼 0 | 請證偽

## 3 上輪藥方落點

重載時舊模型漏送 medium → `1967544` 的 `apps/web/src/App.tsx` 送出有效性檢查與 `apps/web/src/ModelSelection.test.tsx` 回歸測試 → 修正前 `1 failed, 3 passed`；修正後 `4 passed`，全 Web `50 passed`。

## 4 有意不改

無。

## 5 未決呈裁

無。負責人 Web 操作驗收及封存模型 usage／成本觀測仍依 task 3.1 待完成，非本次藥方回驗條件。

## 6 退出條件

本次藥方放行判據＝重載窗口送出確實停用，載入後有效選取恢復，回歸測試可重現並通過；不得新增安全或契約回歸。

## 7 返回格式

一句話結論；每條發現五行：哪兒／什麼錯／具體後果／怎麼修／證據；附外包檢查與我查閱的檔案；末行 `CLEARED` / `NOT CLEARED(nB/nM/nm)`。

## 8 預算

讀取面＝`git diff 46961c9 1967544`、本派單及首輪紅隊回報；不重讀全卡、不重開已閉環取捨。
返回長度＝12 行上限。
續用還是新起＝新起隔離會話，由同通道獨立回驗藥方。
