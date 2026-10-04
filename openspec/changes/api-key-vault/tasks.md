# api-key-vault — tasks（v0.2）

- [ ] 0.1 macOS／Linux 跑 `probes/keyring_fernet_probe.py` 並存原樣輸出（無環境則在 PR 登記「未探針」並維持 D1 的 503 退路）
- [x] 0.2 負責人批准 `contracts/openapi.yaml` 增加 `/v1/keys*`（2026-10-04，與 risk-gate-mvp tasks 1.2 同批；欄位 N8、N9）
- [ ] 1.1 `eval/acceptance/matrix.yaml` 新增 M-020（金鑰不回顯）、M-021（密文竄改即拒）、M-022（主密鑰後端白名單與故障不重建）、M-023（日誌不含金鑰）
- [ ] 1.2 先寫失敗測試：驗收 #2～#4、#6、日誌擷取、無主密鑰 503
- [ ] 2.1 主密鑰取得鏈與後端白名單（D1）
- [ ] 2.2 `vault`（寫入／刪除／列表）與 `vault_secret`（解密）兩模組、`SecretStr`（D2、D3）
- [ ] 2.3 `vault_secret` 併入 `risk-gate-mvp` 架構測試（只准 `egress` 匯入）
- [ ] 3.1 `make gate` 原樣輸出入 proposal「實錄結果」；PR 首屏決策→落點對照表
