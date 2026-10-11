# 設計

版本：v0.2

## Context

見 proposal.md「Why」及 verification.md 原樣診斷。現有 API 密文已在 SQLite、OS API 主密鑰仍在；會話主密鑰尚無紀錄。repo 相對預設路徑使工作樹各自讀不同金鑰庫。依賴上一卡 chat-history-persistence bacd6e0，已在本卡功能分支堆疊整合供開發，兩張卡分別驗收合入 dev。

## Goals / Non-Goals

目標＝同 OS 使用者、同電腦、新版 gateway 在不同工作樹及重啟後讀同一持久資料；成功前保存；既存密文及金鑰保留。這張卡不改風險分類、HTTP 契約、SQLite schema 或 Redis live volume，不提供主密鑰匯出、輪換、跨機同步或在瀏覽器保存憑證。強制終止前未獲成功回覆的請求不宣稱已保存。

## Decisions

| 決策 | 理由／替代與代價 | 證偽欄 |
|---|---|---|
| D1 沿用 keyring==25.7.0 受信任後端；Windows 設 persist=2，本機 OS 使用者範圍 | 沿用已存在的 OS 金鑰，不自行做 DPAPI 密文檔或明文 .env 持久化；機器管理員與同使用者程序仍在信任邊界內 | secure_key_persistence_probe.py：two_master_domains_survive_process_restart=true、machine_local_persistence=true；見 verification.md |
| D2 platformdirs==4.4.0，user_data_path(hybrid_agent, appauthor=False, roaming=False)，保留兩把獨立主密鑰名稱 | 不依 repo/cwd；不選每工作樹獨立 store。API hybrid_agent/master-key、會話 hybrid_agent/history-master-key 保持；顯式初始化時把本服務現有 Windows 憑證改成本機持久而保留值 | 同探針 path_independent_of_worktree=true；另一程序與 cwd 已實跑 |
| D3 固定使用者資料根；vault.db 與 history-backups 放其下，Redis live volume 不換 | 屬取捨：新版不同工作樹共用資料；需避免並行維運。新增 HYBRID_DATA_DIR，既有 HYBRID_VAULT_PATH、HYBRID_HISTORY_BACKUPS_PATH 明確絕對值可覆寫其子路徑；相對、UNC、網路、連結／reparse 路徑固定拒絕，不 fallback 到 repo |
| D4 專用資料根 ACL：本使用者、SYSTEM、Administrators；POSIX 0700 目錄／0600 檔 | 不沿用父目錄其他讀者權限；共享使用者不是隔離租戶。POSIX 權限尚未真棧驗收，在實作驗收 Linux CI 證偽 | secure_key_directory_acl_probe.ps1：protected_acl=true、principals_match=true；probe 路徑及 ACL 完全不碰現有資料 |
| D5 storage_ops init 只在 gateway 停止、取得固定 OS 使用者生命週期鎖時顯式設定；正常啟動只讀主密鑰 | 屬取捨：用一次 CLI 取代不透明自動生成。鎖放固定 user_data_path(hybrid_agent, appauthor=False, roaming=False)/locks/key-lifecycle.lock，不依 HYBRID_DATA_DIR 或其他 path override；涵蓋兩個 OS 金鑰名稱。Windows msvcrt 一位元組非阻塞鎖、POSIX flock；取得前不得讀後生成 key，持有至全部 read-back 完成。新版 gateway 同樣持有這把排他鎖整個 lifespan，第二個服務固定停用金鑰／會話功能；本機單使用者單 gateway 是明定取捨。程序退出由 OS 釋放鎖，不用刪鎖檔判斷狀態。先核對 API 庫／Redis；只有各自空儲存及無主密鑰才生成；有資料則逐份驗證原金鑰後保留。環境 override 仍優先；存在但無效不能改讀其他來源。可顯式把已驗證的環境主密鑰存 OS，正常啟動不私自複製 |
| D6 新初始化成功前讀回驗兩把 key，API 密文每次 transaction synchronous=FULL、commit 及關閉後才 200；會話沿用同連線 WAITAOF | 不等 shutdown hook 才保存。API 不改 SQLite schema；關閉／commit 失敗固定 VAULT_UNAVAILABLE。兩把 key 部分寫入故障保留已建立的 key，重跑逐一驗證，不以新值替換 | 合成 API 同 probe api_ciphertext_survives_process_restart=true；生產永久 API 寫入故障與 subprocess kill 驗收列 tasks，未冒稱已實作 |
| D7 顯式 migrate-vault --source <絕對舊路徑>；資料停寫、只讀來源，SQLite backup 到目標同檔案系統暫存，再完整解密／schema／integrity 驗證 | 屬取捨：不掃描、不合併多份來源、不轉寫真實金鑰給外部。目的地已存在則拒絕；用排他初始化鎖、暫存檔 flush／fsync 後 os.link 原子不覆寫發佈再移除暫存別名；完整標記持久保存前不認成功，POSIX 同步目錄、Windows 驗 kill 後重開而不宣稱斷電保證，完整前不啟用目標。CLI 中斷留下未完成標記，重新啟動固定停用直至完成或操作者回滾；原資料及主密鑰不刪。原子發佈與 SQLite backup 已探針；既有庫選擇及不自動合併屬取捨 |
| D8 固定狀態文案與設定說明，不回主密鑰、密文或絕對路徑；缺失或故障均 fail-closed | 屬取捨：本卡不加 HTTP 端點，沿用 /v1/keys 與 /v1/conversations 的固定錯誤及 no-store／no-echo；CLI 顯示固定代碼，不把密鑰放命令列。原 API 自動產生主密鑰改為顯式設定，文件清楚列操作 |

## Risks / Trade-offs

- OS 金鑰圈不可用／鎖定 → 503 及固定本機操作說明，不回退明文，不重建已有資料主密鑰。
- 使用者切換帳號、刪除 OS 憑證或換機 → 不保證能解密，既有密文保留；跨機 recovery 另卡。
- 顯式路徑的存取 ACL 修正 → 只限制新建的專用資料根；既有非專用目錄拒絕，不能更改其祖先或其他應用的 ACL。
- 多個新版工作樹服務操作共用資料 → 日常 SQLite／Redis 自身序列化；所有初始化／移轉與新版 gateway 共用 OS 使用者固定生命週期鎖；另核對不支援新鎖的舊產品程序不在運行，不只檢查一個 TCP 埠。無法證明舊服務停寫就拒絕維運，不在獲鎖後容許新服務開始保存。
- 對既有資料採用預設位置可能遮蔽舊資料 → 穩定根不存在或有未完成設定時，給設定指引，不自動建立另一份空金鑰庫掩蓋來源；操作者可明確指定舊絕對路徑暫時運行。

## Migration Plan

負責人已指示「開始實做」；以 chat-history-persistence bacd6e0 作堆疊開發依賴，依其最新版回驗會話相關介面。本卡只做主密鑰及 API 庫的顯式採用／移轉，Redis live volume 不變。停服務、備份原密文但不備份主密鑰、顯式指定一份來源、核對 OS 來源可解密所有供應商、移轉與驗證後啟動；回滾明確指定原 vault path 及原備份路徑，保留原 OS 金鑰和 Redis volume。任何失敗不以空 store 假裝成功。

## Open Questions

無技術未決。方案已寫死；負責人於 2026-10-11 批准實作；上一卡尚未合入 dev，維持兩張卡各自驗收合入。知識時點 2026-10-11，Windows OS 主密鑰／路徑／ACL 探針是已驗證，真產品停止重開、資料移轉與 Linux 真棧仍待實作驗收。

## 實作評審訂正

D4：金鑰庫檔案與 SQLite sidecar 每次開啟重新核對擁有者及權限，既有寬鬆檔案拒絕，不只核對父目錄；新檔明確限制讀者。冷備份採同一 checked_path／ACL 路徑，新建副本的所有子目錄與檔案限制權限，完成前拒絕任何連結或不安全節點。POSIX 原生容器已驗 0700／鎖檔 0600／跨根排他與 kill 釋鎖，完整 Linux gateway CI 仍未實跑。證偽：test_wide_file_rejects_reopen_and_deleted_key_replay、test_cold_backup_rejects_wide_directory_before_docker、test_cold_backup_secures_copied_tree。

D5：即使 Redis 為空，只要管理備份根尚有任何資料且會話主密鑰缺失，初始化拒絕所有主密鑰寫入，保留復原可能。備份 metadata 錯誤沿用 HISTORY_UNAVAILABLE，只停用會話，不使 API 金鑰庫故障。證偽：test_backup_without_history_key_blocks_all_key_writes、test_backup_metadata_failure_preserves_api_vault。

D7：既有 schema 必須只有 provider 主鍵自動索引，額外索引或外鍵拒絕；避免 INSERT OR REPLACE 因額外唯一限制刪除另一供應商。證偽：test_extra_unique_index_rejected_before_migration、test_valid_migration_preserves_two_providers_same_last4。
