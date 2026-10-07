# api-key-vault — tasks（v0.2）

- [x] 0.1 macOS／Linux 未探針（本機無環境；proposal／PR 登記並維持 D1 的 503 退路）
- [x] 0.2 負責人批准 `contracts/openapi.yaml` 增加 `/v1/keys*`（2026-10-04，與 risk-gate-mvp tasks 1.2 同批；欄位 N8、N9）
- [x] 1.1 `eval/acceptance/matrix.yaml` 新增 M-020（金鑰不回顯）、M-021（密文竄改即拒）、M-022（主密鑰後端白名單與故障不重建）、M-023（日誌不含金鑰）
- [x] 1.2 先寫失敗測試：驗收 #2～#4、#6、日誌擷取、無主密鑰 503
- [x] 2.1 主密鑰取得鏈與後端白名單（D1）
- [x] 2.2 `vault`（寫入／刪除／列表）與 `vault_secret`（解密）兩模組、`SecretStr`（D2、D3）
- [x] 2.3 `vault_secret` 併入 `risk-gate-mvp` 架構測試（只准 `egress` 匯入）
- [x] 3.1 `make gate` 原樣輸出入 proposal「實錄結果」；PR 首屏決策→落點對照表（PR #12 的完整 head 已由 PR #19 整合至 dev；#12 為 CLOSED，不冒稱 MERGED）

## 交付核對（2026-10-07）

PR [#12](https://github.com/yue083139/hybrid_agent/pull/12) 為 CLOSED；其 head `2b758565d48dc694f498d20983095f9fcd2360f5` 已完整包含於 PR [#19](https://github.com/yue083139/hybrid_agent/pull/19) 的合併提交。`git merge-base --is-ancestor <head> 3ec269b` 退出 0；負責人裁「19可合，看一下前面的pr有沒有需要關閉或修改的」。金鑰庫交付已完成，macOS／Linux 未探針的歷史限制與 503 退路保留。

完整 PR 提交、主規格同步與保留事項見 `docs/reports/2026-10-07-openspec-status-closeout.md`。
