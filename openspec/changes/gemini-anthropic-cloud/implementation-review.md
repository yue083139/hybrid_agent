# Gemini／Claude 實作雙通道派單（v0.1）

## 0 抬頭

評審對象＝Gemini／Claude 雲端接線（gemini-anthropic-cloud v0.1）@ 本卡 implementation commit；本輪 reviewer 對碼範圍為此 HEAD 對 62a379e 的 diff、新增驗收與本機 HTTP 探針。
基線＝dev 4c5291b；本輪 commit＝`git log --oneline 62a379e..HEAD`。
通道＝依呼叫分別派紅隊與架構；不告知另一通道結論。
約束＝禁改工作樹；禁跑真雲端 API；只用本機合成資料。
知識時點＝2026-10-05。

## 1 範圍

本輪＝定點：implementation diff、新增測試及 `probes/remaining_cloud_http_probe.py`。
本卡至今全卡掃次數＝提案輪 1；本輪為 S 檔實作第二次、定點對碼。

## 2 斷言清單

A-1 | 結論＝Gemini 與 Anthropic 使用固定官方 host 及明確 transport，不採用環境代理、轉址或 SDK 重試，且 SDK 日誌不輸出內容 | 稿內落點＝`services/gateway/src/hybrid_gateway/providers.py:17`「for _namespace」及 `:108`「_additional_client」；`design.md:15`「D1」 | 理由＝供應商 SDK 預設網路與診斷能力可能引入非預期出境或洩漏 | 已自對碼＝門禁原樣 `335 passed in 22.55s`；新增 SDK error、hostile environment、log 與資源關閉驗收 | 請證偽
A-2 | 結論＝完整分頁並驗證帳號模型後才發當則內容，SENSITIVE 僅送 masked 並本機還原，分類故障零雲端呼叫 | 稿內落點＝`services/gateway/src/hybrid_gateway/providers.py:148`「_additional_model_ids」、`:194`「_additional_chat」；`design.md:21`「D2」、`:28`「D3」 | 理由＝模型欄位不經分類，仍須限制目的地及走 egress | 已自對碼＝本機 HTTP JSON 兩家 `safe_and_masked_restored=true`、`missing_key_zero_calls=true`；fail-closed 與新增端點測試包含在 335 passed | 請證偽
A-3 | 結論＝OpenAPI metadata 列舉只擴至三家，前端驗證 provider 符合當次選型並隔離舊請求回應 | 稿內落點＝`contracts/openapi.yaml:1`「v0.3」；`apps/web/src/api.ts:81`「parseModels」、`:93`「parseConnection」；`design.md:34`「D4」 | 理由＝落實批准的四項差異且不擴 /v1/chat 契約 | 已自對碼＝前端 `Tests 31 passed`、typecheck／lint／build 退出 0；HTTP 探針兩家 `models_and_connection=true`、`origin_and_body_zero_calls=true` | 請證偽

## 3 上輪藥方落點

提案輪紅隊與架構均 CLEARED、無阻斷藥方，見 `verification.md` 的原始回報。提案輪曾自查 D3 指令 cwd 及 M-038 契約 schema 測試檔名並更正。

本輪紅隊初次結果＝`implementation-review.review-red.md`：NOT CLEARED(1B/1M/0m)。發現 SDK 使用 `google_genai.*` 日誌命名空間且解析警告可包含上游不可信值；另 Gemini SDK 把畸形後續分頁轉成空清單，錯誤回應仍顯示連線成功並送出 POST。
架構回報＝`implementation-review.review-arch.md` 初次 NOT CLEARED(1B/0M/0m)：指出 `warnings.catch_warnings()` 跨非同步等待修改程序共用警告過濾器，並行完成會洩漏警告。修復＝移除暫時過濾器，HTTP response hook 在 Gemini SDK 解析前依 SDK 型別樹驗證原始模型分頁與聊天回應內所有列舉值，異常固定錯誤；新增交錯完成並行負例及未知 safety category／severity／modality 三項負例。作者復測 provider＝`60 passed`，ruff＝`All checks passed!`。請兩通道聚焦重跑並行警告反例、巢狀列舉與畸形分頁零 POST。
紅隊定點回驗＝`implementation-review.review-red.md` CLEARED：163 項 gateway／契約測試、31 enum paths 的 93 項本機變異零敏感警告、前端 31 項及建置／lint／typecheck、正式本機 HTTP 探針均通過。架構定點回驗＝`implementation-review.review-arch.md` CLEARED：163 項定點測試及 SDK 邊界核對通過；其獨立副本缺 `apps/web/dist`，該次首頁探針未認綠，作者已在正式工作樹重建前端並重跑本機 HTTP 探針，完整結果記於 `verification.md`。

## 4 有意不改

既有 egress 路由與分類實作（非本卡範圍）；原 `provider-adapters` 歷史提案；#16／M-053／M-055 分類 follow-up；`.env`、真實金鑰與其他工作樹均未改。

## 5 未決呈裁

全量分類門檻實錄失敗：`high_risk_recall=0.927835`、`residual_exposed=1` 等六項，詳 `verification.md` 與 `probes/results/eval-20261005T053633Z.summary.json`；本卡未改分類程式或資料集，歸既有 #16，由主人 @yue083139 追蹤；本輪不以此豁免檢查轉接器引入的回歸。
真帳號回答未跑：缺本機金鑰設定，由負責人在本機網頁填入；阻塞「真帳號成功」認綠，不阻塞合成線路實作。

## 6 退出條件

0 個產品、安全或契約阻斷；凡阻斷都須指出具體觸發與落點。已知評估紅按既有失敗如實標記，不得當本卡綠。其他完整性問題進 follow-up 並寫主人。

## 7 返回格式

一句話結論；每項發現依序寫：哪兒、什麼錯、會怎樣、怎麼修、指令與原樣輸出；附外包檢查、檔案清單、末行 `CLEARED` 或 `NOT CLEARED(nB/nM/nm)`。

## 8 預算

讀取面＝`git diff 62a379e HEAD`、新增測試、探針、契約及三份相關設計決策；返回最多 20 行；續用提案通道，因同卡已有完整提案評審。
