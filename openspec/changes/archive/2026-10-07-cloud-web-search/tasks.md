# 雲端連網搜尋任務（v0.2）

## 1. 提案與契約

- [x] 1.1 從 origin/dev a3ca0ff 開分支，核對三家轉接器現況與官方文件（OpenAI／Google 文件被出口代理擋，以 SDK 型別為準）。
- [x] 1.2 合成線路探針與原樣輸出，標示真帳號未跑。
- [x] 1.3 四件套、contract-delta 與 M-057～M-061 矩陣。
- [x] 1.4 提案紅隊與架構各一輪；架構 1M 與兩通道次要項已改稿 v0.2，開方兩通道回驗皆 CLEARED。
- [x] 1.5 負責人 2026-10-05 原話「批准」contract-delta。

## 2. 先驗收後實作

- [x] 2.1 先紅：三家工具欄位、metadata 無工具、SENSITIVE 只送 masked、故障零出境仍綠。
- [x] 2.2 先紅：最終文字擷取（含 Claude 多塊引用）、來源驗證與去重（含空主機名）、Gemini 鉤子放行 groundingMetadata、未知區塊／pause_turn／金鑰回顯拒絕。
- [x] 2.3 先紅：400 單次降級、其他錯誤零重送。
- [x] 2.4 先紅：契約 schema、前端 parser 與來源連結。
- [x] 2.5 實作 providers／egress／models／契約／前端。

## 3. 驗證與交付

- [x] 3.0 來源 FIX：先紅 5 failed；實作後安全回歸 112 passed、gate-pr 綠；真帳號 OpenAI 日期正確、來源 2 筆。完整 make gate 已補跑，分類評估紅項照實保留。

- [x] 3.1 `make gate` 全量、前端 build，原樣輸出入 verification.md；2026-10-06 初跑分類四項紅，FIX 後再跑七項紅；gate-pr 與 build 綠，全量未綠，詳見 verification.md「FIX 後全量門禁」。
- [x] 3.2 實作紅隊與架構各一輪，原通道回驗皆 CLEARED。
- [x] 3.3 負責人已推送並裁可合；PR #22 已合併至 dev（58bb819），GitHub gate-pr 通過。
- [x] 3.4 補記本機 API 與負責人網頁驗收：2026-10-07 新版網頁來源已顯示，負責人原話「有了，卡做收尾」。本次貼出的是台股查詢，未提供精確日期問題與 provider／model／route；M-061 維持 partial，剩餘補驗由 @yue083139 接續，不能將跨次結果當作同次全通過。

## 收尾（2026-10-07）

上述勾選表示執行與交付已完成，不表示完整門禁轉綠。負責人已裁可合並要求收尾；分類七項紅沿 #16、Gemini 搜尋建議、M-061 精確日期問題的同次網頁補驗與計價／降級標示均由 @yue083139 承接，見 verification.md「負責人網頁補驗與收尾」。
