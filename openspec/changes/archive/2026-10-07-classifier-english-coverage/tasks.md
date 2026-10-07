# classifier-english-coverage — tasks（v0.1）

## 1. 提案與驗收

- [x] 1.1 完成提案輪紅隊＋架構評審與返修，保持四件套一致；兩通道皆 CLEARED，負責人終審於合入前。
- [x] 1.2 先寫 E1 全文相等與 I03／I05／M25／M27 規則命中永久測試，改詞前實跑：1 failed, 68 passed。

## 2. 實作與出貨探針

- [x] 2.1 SYSTEM_TEMPLATE 逐字改 E1，schema 與解析路徑維持；分類器與規則測試 69 passed。
- [x] 2.2 shipped 的 english／holdout／regression 各三輪完成（327 次），新實錄與摘要入庫；敏感放行 0/36、3/30、6/123，良性誤擋 0/30、0/24、3/84，符合 proposal 驗收。

## 3. 依賴卡與驗證

- [x] 3.1 回寫 risk-gate-mvp D6：增加英文 40 筆、EH07、英文獨立零放行讀數與負例 tasks；回寫 masked-prompt-tuning D1，v4 作歷史、E1 作現行並註明注入退步。
- [x] 3.2 訂正前 git grep 列全部引用；有意不改清單落 verification.md，不改契約；M-052 維持 uncovered 至 gate-eval 落地。
- [x] 3.3 跑 openspec validate 與 make gate，實作輪兩通道 CLEARED；design 對照、門禁與上線阻塞落 verification.md。
- [x] 3.4 負責人 S 檔終審：裁定本卡提示詞改善可交付，EH07 繼續阻塞出境上線；推送與合入由負責人執行。

## 交付核對（2026-10-07）

PR [#9](https://github.com/yue083139/hybrid_agent/pull/9) 已合併；負責人終審原話「批准可合」。3.4 的提示詞改善交付與合併已完成；EH07 與英文零放行門檻仍阻塞完整安全驗收。M-052 維持原狀，不因歸檔轉 covered。

完整 PR 提交、主規格同步與保留事項見 `docs/reports/2026-10-07-openspec-status-closeout.md`。
