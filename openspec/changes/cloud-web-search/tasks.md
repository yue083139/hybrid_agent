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

- [ ] 3.1 `make gate` 全量、前端 build，原樣輸出入 verification.md；gate-pr 與 build 綠，gate-eval 本容器無 Ollama 未能跑，待負責人本機補跑。
- [x] 3.2 實作紅隊與架構各一輪，原通道回驗皆 CLEARED。
- [ ] 3.3 負責人推送後建立 PR 回 dev，終審由負責人。
- [ ] 3.4 負責人本機網頁真金鑰問「今天幾月幾號」，記 route、日期正確否、來源筆數；未跑保持 M-061 uncovered。
