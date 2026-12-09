# 驗證實錄

新增驗收先跑原碼：`pytest -q services/gateway/tests/test_conversation_numbering.py`

```text
9 failed in 0.78s
```

涵蓋刪除 1、5、11，刪光後重建、改名與同時建立；原碼均持續遞增而失敗。

## 修正後

會話/API 自驗：43 passed in 14.39s。獨立對抗評審：51 passed in 44.29s，確認產品模組載入副本。

Redis 真棧只操作隨機 probe 命名空間的合成 bytes，五項 PASS，完整輸出見 probes/results/conversation-number-redis.txt；最後刪除本次三個 probe key。

## 完整 PR 門禁

指令：make gate-pr SHELL="C:/Program Files/Git/bin/bash.exe"；使用離線本機 uv cache 與既有 npm 依賴。退出碼 0，原樣輸出見 gate-pr.txt。

~~~text
All checks passed!
536 passed, 1 skipped in 286.08s (0:04:46)
136 passed, 1 skipped in 14.36s
Tests 61 passed (61)
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 19 passed, 0 failed (19 items)
gate-agents: 0 處漂移
~~~

## 評審與交付

B 檔提案架構：CLEARED；實作對抗：CLEARED。M-083 已轉 covered。無實作偏離。
原工作樹 Git 目錄唯讀；嘗試建立 feature 分支的升權被自動審批拒絕，理由是已有可寫副本。故成果留在 .tmp/conversation-smallest-number 的 feature 分支，另交付 patch；原工作樹未套用，未推送、未建立遠端 PR，遠端 CI 未跑。

有意不改：舊 Redis history:v1:ordinal 鍵、提案期基線輸出與原始派單輸出保留。

提案評審 followup 已由本卡作者以 Redis 真棧負例完成，無需另立卡。
