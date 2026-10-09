## 0 抬頭
評審對象＝openspec/changes/cloud-model-tiers/（proposal、design、tasks、specs）@ v0.2；2026-10-10 負責人增補裁定已記錄。
基線＝dev 3b330af；本輪 commit＝5b8e872..HEAD（評審員自己 git show）。
通道＝紅隊。
約束＝禁改真實工作樹；禁呼叫雲端 API；只回驗兩項 P2 與負責人要求的瀏覽器偏好，不新增全卡掃。
知識時點＝2026-10-10。

## 1 範圍
本輪＝定點，僅 5b8e872..HEAD 差異及直接依賴。
本卡至今全卡掃次數＝1；只做藥方回驗。

## 2 斷言清單
A-1 | 結論＝medium 與搜尋均通過且無 failure 才退出 0，429、單項失敗及缺欄位退出 1 | 稿內落點＝probes/cloud_model_capability_probe.py:33 | 理由＝上游失敗不使用 outcome，避免假綠 | 已自對碼＝6 passed in 9.17s；修前 4 failed, 2 passed in 12.17s | 請證偽
A-2 | 結論＝依廠商只保存手選模型 ID，跨掛載與切廠商恢復；儲存例外不阻止對話 | 稿內落點＝apps/web/src/modelPreferences.ts:5、apps/web/src/App.tsx:51 | 理由＝負責人要求 cookie 之類的瀏覽器儲存，採 localStorage 避免隨 HTTP 傳送 | 已自對碼＝ModelSelection.test.tsx 8 passed；修前 1 failed, 7 passed | 請證偽
A-3 | 結論＝保存模型失效時允許同廠商主力 medium 回退，無主力仍禁止送出 | 稿內落點＝apps/web/src/App.tsx:38、apps/web/src/ModelSelection.test.tsx:91 | 理由＝負責人裁定「若保存的模型失效預設可以用主力模型(放行)」 | 已自對碼＝ModelSelection.test.tsx 8 passed，含失效回退 medium 與無主力負例 | 請證偽

## 3 上輪藥方落點
探針假綠 → probes/cloud_model_capability_probe.py:33、test_model_capability_probe_cli.py:40 → 修前 4 failed, 2 passed；修後 6 passed。
保存手選模型 → modelPreferences.ts:5、App.tsx:51 → 修前 1 failed, 7 passed；修後 8 passed。
落點集合請獨立 git grep -n -e 'savedModel' -e 'saveModel' -e 'failed_or_incomplete' -- :/；真實工作樹無 .env，未建立跨會話記憶檔。

## 4 有意不改
proposal-review-red.md、proposal-review-arch.md 保留歷史派單；2026-10-10 新裁定取代「失效等待重選、不自動加價」。既有分類鏈、契約及 gate-eval 門檻不改。

## 5 未決呈裁
無。本卡既有 gate-eval issue 依負責人原文「gate-eval是issue還未解決的問題先放，返修p2後合入」暫不阻塞，仍報紅；task 3.1 手驗與成本待辦保持未勾選。

## 6 退出條件
本輪放行判據＝兩項 P2 藥方與負責人增補行為自洽、0 阻斷及重要錯誤。
輪次上限已觸頂，只接受淨回歸、使原修復失效、假綠掩蓋原病；其餘列 followup。

## 7 返回格式
一句話結論；每條發現五行：哪兒（file:line）／什麼錯／會怎樣／怎麼修／證據（指令 → 輸出）；外包檢查與查閱檔案。
末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。

## 8 預算
讀取面＝git diff 5b8e872 HEAD＋§3 藥方及被訂正字面量 git grep 全集。
返回長度＝20 行上限。
續用還是新起＝新起同一紅隊通道，只做開方回驗，不新增全卡評審。
