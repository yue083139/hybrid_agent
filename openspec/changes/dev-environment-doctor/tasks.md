# dev-environment-doctor — tasks v0.2

## 1. 提案與驗收

- [x] 1.1 核對 `make dev`、`make gate-pr`、`make gate-eval`、`make gate-openspec` 的必要依賴與錯誤輸出；Ollama 對 `dev`／`gate-eval`、OpenSpec CLI 對 `gate-pr` 的角色與現況一致，程式摘錄見 design，環境狀態原樣輸出見 `probes/results/dev-environment-doctor-probe.txt`。
- [x] 1.2 B 檔提案架構通道評審；修復由原通道回驗，確認矩陣 M-085 與各工作流 profile 分級。
- [x] 1.3 先新增 `ops/tests/test_doctor.py` 及 dev 前置失敗不啟程序負例；保存先紅輸出於 `implementation-test-red.md`。

## 2. 實作與驗收

- [x] 2.1 實作唯讀工作流 profile、固定繁中輸出、工具分級與 Python 暫存目錄探測；不回顯例外或環境變數。
- [x] 2.2 接入 `make doctor` 及 `make dev` 的前端建置／服務啟動前檢查，涵蓋 Ollama 與 Redis／Docker；保持 `gate-eval`、`gate-openspec` 的真實退出碼。
- [x] 2.3 跑診斷正負例、dev 啟動失敗負例、相關 ops 測試及 `make gate-pr`，以實際輸出更新本卡與 M-085；門禁紅項與 M-085 狀態見 `verification.md`。
- [x] 2.4 B 檔實作 PR 進行一輪對抗 diff 評審；本輪紅隊 `CLEARED`，無修復需回驗；回報見 `implementation-dispatch-red.review-red.md`。
