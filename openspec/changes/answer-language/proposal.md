# 偏好回答語言：設定頁選繁中／簡中／英文，gateway 以固定系統提示句附帶 v0.2

檔位：S（固定句進模型可見面且隨請求出境＝出境路徑；`contracts/` 新增端點）；主人：@yue083139；狀態：提案 v0.2（提案輪紅隊 NOT CLEARED 0B/1M/3m、架構 NOT CLEARED 0B/2M/1m，藥方已全數落稿，對照見 design「v0.2 返修對照」；S 檔提案輪上限 1 輪，餘由實作輪核）；契約差異（`contract-delta.md`）待負責人批准。
負責人 2026-12-13 原話：「模型補一個設定是"偏好回答語言"，預設選項繁中、簡中、英文，然後每個選項如果被勾選就送進去一條system_prompt告訴模型回答偏好，例如"所有問題請以繁體中文回答，除了專業術語、名詞可使用原文"」。
疊在 `local-model-picker`（契約 0.11.0）之上；該卡先合，本卡契約升 0.12.0。

1. 選「新增 `GET／PUT /v1/answer-language`，值為封閉列舉 `NONE｜ZH_HANT｜ZH_HANS｜EN`；gateway 依列舉查寫死的句子常數，瀏覽器、設定檔與 `egress.dispatch()` 參數都只有列舉、從不經手句子」（design D1、D2、D3）。
2. 選「固定句與自訂指示合為同一系統提示，在 `egress.dispatch()` 單點組裝：語言句在前、自訂指示在後，雲端三家與本機回答同口徑；不改任何路由：判定器故障時照現行規則（雲端目標依高危處置、本地目標本機回答），雲端零呼叫，改由本機回答時語言句照常附帶」（D3、D4）。自訂指示被扣下時系統欄位只含語言句，為此 MODIFIED custom-instructions 兩條需求並改兩條既有測試（D9）。
3. 選「簡中句以簡體字書寫（該行標 `zh-hant: allow`）」：存檔輪實錄中，繁中提問下繁寫簡中句 0/2、簡寫 1/2；英文提問兩者皆 2/2（D5，`probes/results/2026-12-13-answer-language-probe.txt`）。
4. 選「預設 `NONE`」：未設定的使用者出境內容與本卡前位元組相同（custom-instructions D6 不變量）。未決呈裁：若要預設繁中，代價是既有使用者升級後每則回答多一段系統提示、須 MODIFIED「未附帶時呼叫不變」快照並改相應測試；好處是存檔輪實錄中「不指定」時繁中提問 2/2 回簡體。我傾向維持 `NONE`、由使用者在設定頁選一次；不阻塞。

矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-216～M-219。

## Why
本機小模型對繁中提問常以簡體回答（探針實錄），雲端模型也可能依提問語言或訓練偏好切換；使用者目前只能每次在問題裡寫「請用繁中」，或把語言要求塞進自訂指示（要判定、可能被扣下，扣下時語言要求一起消失）。

## 產品現在要不要（merge 第三問）
負責人原話提出（證實需求）。成本：一個設定檔、一個端點、一個設定區塊；每次回答的系統提示多 30～60 字元。

## 有意不改（followup，主人 @yue083139）
- 更多語言（日文等）：列舉可擴，另卡。
- 依提問語言自動跟隨：模型本來就傾向如此，不另做。

## What Changes
- gateway：新增 `answer_language.py`（設定檔讀寫、句子常數）、`api/answer_language.py`；`egress.dispatch()` 加 `language` 列舉參數；`app.py`（建構、lifespan `load()`、傳入）、`api/conversations.py` 傳入；`KeyMediaGuard` 加 PUT 路徑；改 `tests/test_custom_instructions_egress.py` 兩條斷言口徑（D9）。
- contracts：新增端點與 schema（`contract-delta.md`）。
- web：設定頁新增「偏好回答語言」單選區塊。

## Impact
- 規格：`egress-routing` 新增「回答語言固定句」需求並 MODIFIED「自訂指示只能經出境咽喉以供應商系統欄位附帶」；`custom-instructions` MODIFIED「指示的附帶 MUST 依指示等級決定」；`web-console` 新增「偏好回答語言設定」需求。歸檔順序：custom-instructions 先於本卡。
