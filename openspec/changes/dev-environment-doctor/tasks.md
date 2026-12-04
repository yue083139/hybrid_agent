# dev-environment-doctor — tasks v0.1

## 1. 提案與驗收

- [ ] 1.1 核對 `make dev`、`make gate-pr`、`make gate-eval`、`make gate-openspec` 的必要依賴與錯誤輸出，將可引用事實附原樣輸出。
- [ ] 1.2 B 檔提案架構通道評審；修復由原通道回驗，確認矩陣 M-085 與必要／選用分級。
- [ ] 1.3 先新增 `ops/tests/test_doctor.py` 及 dev 前置失敗不啟程序負例；保存先紅輸出。

## 2. 實作與驗收

- [ ] 2.1 實作唯讀診斷、固定繁中輸出、工具分級與安全暫存目錄探測；不回顯例外或環境變數。
- [ ] 2.2 接入 `make doctor` 及 `make dev` 啟動前檢查；保持 `gate-eval`、`gate-openspec` 的真實退出碼。
- [ ] 2.3 跑診斷正負例、dev 啟動失敗負例、相關 ops 測試及 `make gate-pr`，以實際輸出更新本卡與 M-085。
- [ ] 2.4 B 檔實作 PR 進行一輪對抗 diff 評審；修復由原通道回驗，回報評審閉環與門禁狀態。
