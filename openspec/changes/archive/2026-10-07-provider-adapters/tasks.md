# OpenAI 前端接線任務（v0.2）

## 1. 提案與裁定

- [x] 1.1 整合既有前端、風險鏈與金鑰庫；先跑官方SDK解析與真401探針，保存原樣。
- [x] 1.2 記錄負責人「16門檻記為follow-up，優先接線前端，API契約審批通過，雲端先實作OPENAI」。
- [x] 1.3 矩陣M-030～M-034、四件套完成提案紅隊／架構各一輪。

## 2. 先驗收後實作

- [x] 2.1 先紅：SAFE原文／SENSITIVE遮罩還原／故障零出境、缺金鑰、上游錯誤／逾時／redirect、SDK日誌與架構負例。
- [x] 2.2 先紅：前端OpenAI選型／只送當則／未設金鑰／重試／過期回應／連線測試與既有金鑰清空。
- [x] 2.3 同步已批准契約與gateway型別；OpenAI SDK、egress metadata、API入口。
- [x] 2.4 完成前端與同源正式建置，make gate-pr、build及真本機HTTP整合記錄。

## 3. 交付

- [x] 3.1 實作紅隊／架構各一輪；修復由原通道回驗。
- [x] 3.2 新卡、PR首屏與#16 follow-up同步；負責人自行推送後建立PR。
- [x] 3.3 啟動網頁讓使用者填真金鑰，真雲端模型清單＋回答實測；未提供前明示未跑。

## 交付核對（2026-10-07）

PR [#19](https://github.com/yue083139/hybrid_agent/pull/19) 已合併，提案及實作雙通道回驗 CLEARED。該 PR「dev 可用性與前置PR整理完成」記錄真模型清單 HTTP 200，正式 OpenAI 回答 HTTP 200／SAFE／CLOUD／gpt-4.1-nano／answer_nonempty=true／8.75 秒。3.2、3.3 已完成；工具無瀏覽器的視覺驗收限制留在 web-console。Gemini／Claude 已由 PR #20 交付，多輪歷史與模型分組仍為新草案。

完整 PR 提交、主規格同步與保留事項見 `docs/reports/2026-10-07-openspec-status-closeout.md`。
