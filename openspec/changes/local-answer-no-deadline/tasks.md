# 本地回答取消時長限制 v1.0

## 1 提案與驗收
- [x] 1.1 提案紅隊與架構均 CLEARED，附原樣回報。
- [x] 1.2 先寫 timeout、總期限與 lease 永久驗收，記錄原碼紅燈。

## 2 實作
- [x] 2.1 分離 answer read timeout，保留分類與 metadata；永久測試通過。
- [x] 2.2 本地會話解除總期限並續期，故障、取消、刪除與重啟負例通過。

## 3 驗證與交付
- [x] 3.1 本機合成長回答真棧成功保存，記錄耗時及路由。
- [x] 3.2 跑 make gate，全量輸出與歸因入 verification。
- [x] 3.3 實作紅隊與架構均 CLEARED，對照 design 無偏離；提供 feature 提交與 patch。

## 4 合併前條件
- [ ] 4.1 穩定本機 Ollama 後重跑 gate-eval 達全部門檻，負責人終審再合併。
