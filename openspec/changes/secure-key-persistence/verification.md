# 提案驗證

版本：v0.2；知識時點：2026-10-11。

## 本機診斷（只輸出存在性與筆數，不輸出金鑰）

執行 feature chat-history-persistence 的 Python：keyring.get_keyring() 類型、兩個固定服務名 get_password 的 is not None；GET /v1/keys 與 /v1/conversations；SQLite mode=ro SELECT COUNT(*) FROM api_keys。原樣摘要：

~~~text
backend=keyring.backends.Windows.WinVaultKeyring
vault_master_present=True
history_master_present=False
keys_http=200
keys_configured_count=0
conversation_code=HISTORY_KEY_UNAVAILABLE
vault=C:\workspace\hybrid_agent\data\vault.db exists=True row_count=3
vault=C:\workspace\hybrid_agent\.uv-cache\dev-runtime\data\vault.db exists=False row_count=None
vault=C:\workspace\hybrid_agent\.worktrees\chat-history-persistence\data\vault.db exists=True row_count=0
keyring_version=25.7.0
~~~

這只證明路徑分裂及未初始化；沒證明強制停止曾丟失已確認的資料。既有三筆紀錄只讀計數，未解密、未移轉、未修改正式 OS 憑證；目前服務仍從 chat-history-persistence 運行。

## 第三方對標

[Microsoft CREDENTIAL 持久化口徑](https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentiala)：本機持久與 session／enterprise 區分。取本機持久，不加跨機漫遊承諾。
[keyring 官方文件](https://keyring.readthedocs.io/en/stable/)：使用系統金鑰服務；沿用受信任後端，拒絕明文第三方後端。
[platformdirs 官方 API](https://platformdirs.readthedocs.io/en/stable/api.html)：選使用者資料目錄與 roaming=False；固定版 4.4.0 已實跑。

## 合成原樣探針

先在 .tmp/probe-deps 安裝 platformdirs==4.4.0，PYTHONPATH 指該目錄，使用前卡可用 Python，不改產品依賴。首次探針誤用外部 win32cred 模組：passed=false、ModuleNotFoundError、cleanup=passed；訂正為 keyring.backends.Windows 自帶綁定後重跑。

指令：python -B probes/secure_key_persistence_probe.py --output probes/results/2026-10-11-secure-key-persistence.json。
原樣輸出見該 JSON：所有 checks=true、passed=true、cleanup=passed；包含 OS 雙主密鑰與既有 Vault 合成 API 密文在另一程序、另一 cwd 重開解密，磁碟無明文與錯金鑰拒絕。

負例：同指令增加 --corrupt-cipher，原樣輸出見 2026-10-11-secure-key-persistence-negative.json：checks={}、passed=false、failure_type=CalledProcessError、cleanup=passed；negative_exit=1 (expected)。

ACL：執行 probes/secure_key_directory_acl_probe.ps1，原樣 JSON protected_acl=true、principals_match=true、passed=true；只改 .tmp 下隨機合成目錄並清理，無原父目錄權限變更。真 OS 登出、換帳號、斷電、Linux ACL 與完整產品重開尚未實測，不能冒認產品 covered。

## 准入與範圍

四件套、ADR 草案與 M-077～M-080 同批；正式規格、contracts/、migration、產品原碼、真實 .env、記憶檔與既有憑證有意不改。後續實作不能私自沿用前卡 gate-eval 放行。提案雙通道與負責人批准待完成；本輪不是部署修復。

移轉探針補驗：sqlite_backup_integrity=true、atomic_publish_preserves_ciphertext=true、existing_destination_not_overwritten=true；合成九項 checks=true、passed=true、cleanup=passed。SQLite 初次探針未明確關閉來源連線，Windows TemporaryDirectory 清理報 PermissionError，當次 passed=false；改用 closing 關閉兩連線後重跑通過。先前失敗的專用 Temp 密文殘留未宣稱已刪除，OS 合成憑證已刪除且不含正式資料。

v0.2 自檢補正：不同資料根仍共用 OS key 名稱，鎖必須固定在 OS 使用者 profile，而非可覆寫資料根；新版 gateway 也持有相同生命週期鎖，杜絕檢查停寫後又啟動的競態。key_lifecycle_lock_probe.py 兩程序不同 cwd 共用鎖，原樣 other_data_root_cannot_initialize_concurrently=true、kill_releases_lock=true、passed=true、cleanup=passed。原 v0.1 派單及受評 commit 34c273b 保留快照。

提案 v0.1 評審：紅隊 CLEARED；架構 NOT CLEARED(1B/0M/0m)，阻斷在可覆寫資料根的鎖無法保護共用 OS 金鑰。v0.2 已明定固定 profile lifecycle lock，維運與正常 gateway 共用，並補跨根／kill 探針和永久驗收任務；待原通道定點回驗。紅隊隔離登入無 Credential Manager session，OS 正／負探針皆在 CredWrite 提前失敗（WinError 1312），未冒認其 OS 探針通過；主會話實跑九項正例與損毀負例仍有效。紅隊另驗 18 passed in 46.86s、故障零出境 36 passed in 13.77s；主會話既有 crypto／master 11 passed in 0.67s。紅隊 Temp worktree 清理報 Directory not empty，未宣稱完全清理。

鎖範圍永久原型負例：key_lifecycle_lock_probe.py --split-lock → other_data_root_cannot_initialize_concurrently=false、passed=false、cleanup=passed，split_lock_negative_exit=1 (expected)。正確共享鎖的同次正例兩項 true、passed=true。原型不冒稱產品已有 lifecycle lock。

## v0.2 提案閉環

proposal-recheck-red.review-red.md：CLEARED；proposal-recheck-arch.review-arch.md：CLEARED。兩原通道各實跑共享鎖正例退出 0、分裂鎖負例退出 1，確認原藥方閉環，沒有再開全卡掃。

門禁原樣摘要：

~~~text
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 14 passed, 0 failed (14 items)
gate-agents: 0 處漂移
All checks passed!
Progress: 4/4 artifacts complete
~~~

本輪只完成任務卡／探針／評審，未實作或部署；tasks0.3 因負責人批准仍未完成，實作前還需 chat-history-persistence 合入。產品 make gate、停止重開、移轉與負責人實測未跑，M-077～M-080 維持 uncovered。沒有推送、合入、初始化或移轉正式憑證。

## 實作授權與依賴

2026-10-11 負責人明確指示「開始實做」，採用 v0.2 與 ADR-0004。本卡從 origin/dev 3eaa062 開分支，整合會話功能分支 bacd6e0 作開發依賴；未合入或推送 dev。舊提案派單中的「待批准」保留為歷史實錄。

### 驗收先紅

2026-10-11 指令：services/gateway/.venv/Scripts/python.exe -m pytest services/gateway/tests/test_storage_paths.py services/gateway/tests/test_storage_bootstrap.py services/gateway/tests/test_vault_persistence.py -q

原樣結論：3 errors in 0.76s；尚無 hybrid_gateway.storage_paths / storage_ops，exit=1。

前端先紅原樣結論：StorageSetup.test.tsx，Tests 1 failed (1)，Unable to find an element with the text: /先停止所有本機 gateway/；exit=1。

## 實作驗證

make gate 原樣摘要：gateway 512 passed, 1 skipped in 55.99s；ops 98 passed in 10.45s；web Tests 61 passed (61)；ruff／ESLint／typecheck 通過；gate-zh-hant 0、gate-secrets 0、OpenSpec 17 passed 0 failed、gate-agents 0。gate-eval: FAIL，warmup_not_ready / incomplete_or_invalid_results，qwen3:4b 尚未就緒。

真產品合成實錄：probes/results/2026-10-11-secure-storage-product.json，six checks=true、passed=true、cloud_calls=0、cleanup=passed，47128 ms、vault 12288 bytes。正常 HTTP 停止及 gateway／Redis kill 後重新解析 Docker 動態本機埠；跨 cwd、同 OS 主密鑰原值與會話輪次完整。探針以獨立 OS namespace、profile 與 Redis 隔離正式服務，初始化時只在 probe 替換舊服務停寫檢查；正式程式的跨埠拒絕有 test_running_legacy_gateway_on_other_port_refused。Windows 使用者 temp 清理第一版失敗，已修正先終止探針子程序再刪專用合成目錄；不宣稱舊失敗目錄已完全清理。

Windows 建立 symlink 無權限一項 skip；另有不跳過的 reparse attribute 負例。Linux 原生真棧尚未實跑；不冒稱 CI 已綠。合併態全 gate、負責人本卡介面實測與終審仍待完成，M-077～M-080 保持 uncovered。

末次邊界修正後定點驗收：test_storage_bootstrap.py＋test_vault_persistence.py，20 passed in 15.41s；涵蓋空 schema 初始化及額外 trigger 拒絕。

擴充真棧原樣結論：nine checks=true、passed=true、cloud_calls=0、cleanup=passed；47975 ms，移轉 1296 ms，vault_bytes=12288。舊來源 bytes 原樣；存在目的地拒絕；os.link 發佈故障留下未完成標記且原庫可解密，回滾原路徑成功。

## 實作評審藥方先紅

2026-10-11 永久負例原樣結果：3 failed, 16 passed, 1 skipped in 14.73s，exit=1。額外 unique index 被採用；檔案 Everyone ACL 被接受；寬鬆冷備份根在拒絕前已呼叫 Docker。兩通道完整掃描已達上限，修正後只派原通道定點回驗。

## 負責人介面實測

2026-10-11 負責人於對話明確回報「沒問題全部過」。合成預覽 http://127.0.0.1:18424 的桌面與窄版設定操作、假 API 金鑰儲存與重新整理、gateway 重開後末四碼仍在，以及不可用狀態與操作指引均通過。預覽上游阻斷，未輸入正式憑證。本項通過不代表評審回驗、合併態門禁或終審已完成。

## 評審修正回歸

定點首次修正結果：31 passed, 1 skipped in 49.30s。新增備份主密鑰缺失及備份 metadata 故障的永久負例後，全 gateway 結果：520 passed, 1 skipped in 95.84s。產品真棧重跑：nine checks=true、passed=true、cloud_calls=0、cleanup=passed、62798 ms、migration_ms=5813、vault_bytes=12288。檔案開啟新增 Windows ACL 檢查有額外程序成本，移轉耗時較原樣 1296 ms 增至 5813 ms；不冒稱無效能代價。

原生 POSIX 合成容器實錄 probes/results/2026-10-11-native-posix-storage.json：directory_0700=true、wide_existing_refused=true、cross_root_exclusive=true、kill_releases_lock=true、lock_file_0600=true、passed=true；執行本卡實際 storage 模組，只替代 platformdirs 路徑與固定例外型別，並非完整 Linux gateway CI。

最終藥方定點：38 passed, 1 skipped in 55.41s；包含新冷備份副本權限、備份缺 key 與 metadata 故障。新增冷備份驗收後完整 gateway：521 passed, 1 skipped in 95.41s。

修正後 make gate 原樣摘要：gateway 521 passed, 1 skipped in 95.41s；ops 98 passed in 10.20s；web 61 passed；lint／typecheck、gate-zh-hant 0、gate-secrets 0、OpenSpec 17 passed、gate-agents 0。gate-pr 綠。gate-eval: FAIL，incomplete_or_invalid_results／warmup_not_ready，qwen3:4b；完整 make gate exit=1。這是功能分支結果，未宣稱合併態已驗。

## 原通道回驗閉環

受評 fd0d186：紅隊 recheck-implementation-red.review-red.md 末行 CLEARED，定點 38 passed, 1 skipped in 168.55s；另故障零出境 36 passed in 11.10s，解密回填／寬鬆 journal、wal、shm 全 REFUSED。架構 recheck-implementation-arch.review-arch.md 末行 CLEARED，明確指定隔離副本 PYTHONPATH 後定點 38 passed, 1 skipped in 172.24s；額外普通／部分唯一索引 REFUSED。兩通道沒有淨回歸或原修復失效。首次誤匯入原工作樹的測試不認列。

review-codex 兩次退出碼 0、預檢通過，但一次性副本刪除顯示 Directory not empty；未宣稱清理完成。這與合成產品探針 cleanup=passed 為不同資源。

收尾文件 make gate-docs 綠：繁體中文 0、secrets 0、OpenSpec 17 passed、AGENTS 0。仍未推送、建立 PR 或合入 dev，M-077～M-080 不冒稱 covered；待負責人終審及合併態門禁。

## 負責人終審與合併候選複核（2026-10-11）

負責人驗收新頁後明確指示「沒問題了，開pr合入金鑰持久化和make dev預載模型」。兩項功能相依會話 PR #28，保持一卡一 PR。

合併候選 origin/dev 3eaa062＋會話 bacd6e0＋金鑰 0674636＋啟動修復 70e1cd8：make gate 真跑退出 1。gate-pr 全綠：gateway 521 passed, 1 skipped in 84.42s；ops 117 passed, 1 skipped in 14.05s；web 61 passed；ruff、ESLint、tsc、繁體中文 0、secrets 0、OpenSpec 17 passed、AGENTS 0。

真 Ollama 預熱 1: READY，180／180 完整完成、faults={}；短 P95 2.056585 秒、單塊 P95 3.718693 秒、高危召回 95.8763%。gate-eval 三項紅：original_sensitive_safe=3（ZL07、ZL09、ZL10）、masked_cloud_rate=0.7、residual_exposed=1（ZR04）。原樣 eval-20261011T124323Z.jsonl 與摘要保存在啟動卡分支 probes/results/。

分類原碼 risk.py、ollama_client.py、gate_eval.py、cases.jsonl 與 origin/dev 的 git diff --exit-code 輸出空、退出 0；分類模型與時限未變。既有分類品質 followup 主人 @yue083139、GitHub issue #15 https://github.com/yue083139/hybrid_agent/issues/15。缺模型故障已排除，不能把分類品質紅當作通過。負責人先前另卡曾裁定 gate-eval issue 暫放，本次 S 卡仍待明確合併門禁裁定；M-077～M-080 及整體 task 3.2 不先改 covered／完成。

評審雙通道綠；gate-pr 綠；合成真棧與負責人實測綠；全量 make gate 紅。
不都綠，紅在 gate-eval、歸因既有 dev 分類品質問題
