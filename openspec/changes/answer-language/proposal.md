# 偏好回答語言：設定頁選繁中／簡中／英文，gateway 以固定系統提示句附帶 v0.1

檔位：S（固定句進模型可見面且隨請求出境＝出境路徑；`contracts/` 新增端點）；主人：@yue083139；狀態：提案 v0.1，待提案輪雙通道評審；契約差異（`contract-delta.md`）待負責人批准。
負責人 2026-12-13 原話：「模型補一個設定是"偏好回答語言"，預設選項繁中、簡中、英文，然後每個選項如果被勾選就送進去一條system_prompt告訴模型回答偏好，例如"所有問題請以繁體中文回答，除了專業術語、名詞可使用原文"」。
疊在 `local-model-picker`（契約 0.11.0）之上；該卡先合，本卡契約升 0.12.0。

1. 選「新增 `GET／PUT /v1/answer-language`，值為封閉列舉 `NONE｜ZH_HANT｜ZH_HANS｜EN`；gateway 依列舉查寫死的句子常數，瀏覽器與設定檔都只存列舉、從不存句子」（design D1、D2）。
2. 選「固定句與自訂指示合為同一系統提示，在 `egress.dispatch()` 單點組裝：語言句在前、自訂指示在後，雲端三家與本機回答同口徑；路由 BLOCK 時無任何呼叫」（D3、D4）。
3. 選「簡中句以簡體字書寫（該行標 `zh-hant: allow`）」：本機探針中，繁體字寫的簡中句對繁中提問 0/4 照做，簡體字寫者 3/4（D5，探針實錄 `probes/results/2026-12-13-answer-language-probe.txt`）。
4. 未決呈裁：預設值。我傾向**繁體中文**：探針中「不指定」時繁中提問有 3/4 得到簡體回答。不阻塞；負責人裁 NONE 只改一個常數與一條驗收。

矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-216～M-219。

## Why
本機小模型對繁中提問常以簡體回答（探針實錄），雲端模型也可能依提問語言或訓練偏好切換；使用者目前只能每次在問題裡寫「請用繁中」，或把語言要求塞進自訂指示（要判定、可能被扣下，扣下時語言要求一起消失）。

## 產品現在要不要（merge 第三問）
負責人原話提出（證實需求）。成本：一個設定檔、一個端點、一個設定區塊；每次回答的系統提示多 30～60 字元。

## 有意不改（followup，主人 @yue083139）
- 更多語言（日文等）：列舉可擴，另卡。
- 依提問語言自動跟隨：模型本來就傾向如此，不另做。

## What Changes
- gateway：新增 `answer_language.py`（設定檔讀寫、句子常數）、`api/answer_language.py`；`egress.dispatch()` 加 `language` 參數；`app.py`、`api/conversations.py` 傳入；`KeyMediaGuard` 加 PUT 路徑。
- contracts：新增端點與 schema（`contract-delta.md`）。
- web：設定頁新增「偏好回答語言」單選區塊。

## Impact
- 規格：`egress-routing` 新增「回答語言固定句」需求；`web-console` 新增「偏好回答語言設定」需求。
