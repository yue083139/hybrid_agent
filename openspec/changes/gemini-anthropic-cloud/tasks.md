# Gemini／Claude 雲端接線任務（v0.1）

## 1. 提案與契約

- [x] 1.1 從最新 origin/dev 建獨立 feature 工作樹，核對既有 OpenAI 與契約限制。
- [x] 1.2 官方 SDK 合成線路探針與原樣輸出，標示真帳號未跑。
- [x] 1.3 四件套、契約精確草案與 M-035～M-039 矩陣。
- [x] 1.4 提案紅隊與架構各一輪均 CLEARED；無阻斷藥方，實錄見 verification.md。
- [x] 1.5 負責人2026-10-05原話「批准」contract-delta.md，開始凍結契約與完整接線。

## 2. 先驗收後實作

- [x] 2.1 先紅：兩家 SAFE、遮罩還原、分類 exception／timeout／無法解析零 GET／POST、缺金鑰與庫故障。
- [x] 2.2 先紅：分頁、非法 ID、未列模型零 POST、401／429／5xx／redirect／timeout／空白／截斷／金鑰回顯、SDK 日誌、hostile 環境及 client 關閉。
- [x] 2.3 先紅：契約與 models／test、三家前端選型、跨供應商舊回應、只送當則、連線測試與 key 清空。
- [x] 2.4 新增官方 SDK 鎖檔與 providers 實作；擴充架構守門與負例。
- [x] 2.5 同步已批准契約、gateway 型別、前端與兩家連線操作。

## 3. 驗證與交付

- [x] 3.1 make gate／make gate-pr 與獨立 make gate-eval、前端 build、本機 HTTP 同源整合已實跑；gate-pr 綠，評估紅並依歸因記錄於 verification.md。
- [x] 3.2 實作雙通道回驗：初輪紅隊與架構發現診斷輸出問題並修復；紅隊／架構定點回驗均 CLEARED，永久負例與結果見 implementation-review.md、verification.md。
- [ ] 3.3 負責人自行 push 後建立 PR 回 dev；終審由負責人。
- [ ] 3.4 使用者本機網頁填金鑰後驗真模型與回答；未跑保持 partial。
