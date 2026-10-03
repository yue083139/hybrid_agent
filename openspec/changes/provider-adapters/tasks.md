# provider-adapters — tasks（v0.1）

- [ ] 0.1 寫並跑 `probes/provider_sdk_probe.py`（三家 SDK 的列出模型＋一則對話＋一次錯誤金鑰），原樣輸出存 `probes/results/`，回填 proposal 後才送提案輪
- [ ] 1.1 `eval/acceptance/matrix.yaml` 新增 M-030～M-032
- [ ] 1.2 先寫失敗測試：假 HTTP 回應下四轉接器的成功、未設金鑰、401／429／5xx
- [ ] 2.1 `ChatProvider` 介面與四實作
- [ ] 2.2 列出模型與測試連線端點（契約變更另經負責人批准，屬 S 檔則拆卡）
- [ ] 2.3 `make gate-provider-live`
- [ ] 3.1 `make gate-pr` 原樣輸出入 proposal「實錄結果」
