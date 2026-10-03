# api-key-vault — tasks（v0.1）

- [ ] 0.1 macOS／Linux 跑 `probes/keyring_fernet_probe.py` 並存原樣輸出（無環境則在 PR 登記「未探針」並維持 D1 的 503 退路）
- [ ] 0.2 負責人批准 `contracts/openapi.yaml` 增加 `/v1/keys*`
- [ ] 1.1 `eval/acceptance/matrix.yaml` 新增 M-020～M-023
- [ ] 1.2 先寫失敗測試：驗收 #2～#4、日誌擷取、無主密鑰 503
- [ ] 2.1 主密鑰取得鏈（D1）
- [ ] 2.2 SQLite＋Fernet 儲存（D2）、`SecretStr`（D3）
- [ ] 2.3 來源檢查中介層（D4）
- [ ] 2.4 `vault.get_secret()` 只供 `egress` 呼叫，併入 `risk-gate-mvp` 的架構測試
- [ ] 3.1 `make gate` 原樣輸出入 proposal「實錄結果」；PR 首屏決策→落點對照表
