## 0 抬頭
評審對象＝openspec/changes/secure-key-persistence 四件套 @ v0.2。
基線＝dev 3eaa062；本輪 commit＝06d6a8a..HEAD，請自行 git diff。
通道＝紅隊；約束＝禁改真實工作樹，禁雲端 API 與正式 OS 金鑰／資料，只可使用隔離合成資料。
知識時點＝2026-10-11。

## 1 範圍
本輪＝定點回驗：檔案 ACL 與刪除後回填原藥方，及本次修正造成的淨回歸；僅修正 diff 與必要接線，禁止第三次全卡掃。
本卡至今全卡掃次數＝2；S 檔全掃上限已到，依原通道藥方回驗。

## 2 斷言清單
A-1 | 結論＝既有檔案寬鬆 ACL 拒絕，不能採用刪除後回填的密文 | 稿內落點＝design.md:44「D4」、storage_paths.py:130「secure_file」、vault.py:46「connect」 | 理由＝每次開啟驗擁有者與權限 | 已自對碼＝38 passed, 1 skipped in 55.41s，含 wide_file_rejects_reopen_and_deleted_key_replay | 請證偽
A-2 | 結論＝移轉拒絕額外索引，正常同末四碼跨供應商不丟資料 | 稿內落點＝design.md:48「D7」、vault.py:95「index_list」 | 理由＝只接受凍結 schema 的 provider 主鍵 | 已自對碼＝38 passed, 1 skipped，extra_unique_index_rejected_before_migration 與 valid_migration_preserves_two_providers_same_last4 通過 | 請證偽
A-3 | 結論＝冷備份入口拒絕寬鬆根，新副本樹權限明確限制 | 稿內落點＝design.md:44「D4」、history_ops.py:78「cold_backup」 | 理由＝和 gateway 共用安全路徑與 ACL | 已自對碼＝38 passed, 1 skipped，cold_backup_rejects_wide_directory_before_docker、cold_backup_secures_copied_tree 通過 | 請證偽
A-4 | 結論＝備份存在且無會話 key 時零主密鑰寫入，metadata 故障保留 API 正常 | 稿內落點＝design.md:46「D5」、storage_ops.py:140「backup_present」、app.py:65「prune_backups」 | 理由＝避免復原失效及維持既有固定錯誤語意 | 已自對碼＝38 passed, 1 skipped，backup_without_history_key_blocks_all_key_writes、backup_metadata_failure_preserves_api_vault 通過 | 請證偽

## 3 上輪藥方落點
檔案擁有者與權限 → storage_paths.access_acl／secure_file、Vault constructor／connect、vault_secret.get_secret；永久寬鬆 ACL 回填測試。
額外索引限制 → Vault.validate_existing index_list／index_info／foreign_key_list；額外 unique index 拒絕及正常跨供應商保存測試。
冷備份入口 → history_ops.cold_backup checked_path／secure_directory 與副本 secure_file／directory_acl；Docker 前拒絕及副本樹永久驗收。
自證指令：python -m pytest 三份 storage 測試與 test_history_ops.py -q -p no:cacheprovider → 38 passed, 1 skipped in 55.41s；全 gateway 521 passed, 1 skipped in 95.41s。真產品 nine checks=true、passed=true、cloud_calls=0、cleanup=passed。
請獨立 git grep -n -e secure_file -e directory_acl -e validate_existing -e backup_present -- :/ 求差集；正式 .env 有意不改、不輸出，無倉外記憶檔修改。

## 4 有意不改
contracts/、SQLite schema、Redis live volume、風險分類與 gate-eval 判定不改；原完整評審回報及歷史提案事實保留。M-077～M-080 維持 uncovered，尚未合併態門禁及終審。

## 5 未決呈裁
無技術未決。完整 Linux gateway CI 未實跑；POSIX 實際 storage 模組原生容器探針通過。已知 qwen3:4b 未就緒交負責人，不擴大本輪。

## 6 退出條件
放行＝原藥方已修復且 0 淨回歸、0 使原修復失效、0 假綠掩蓋原病；其他 followup 不阻塞。不得擴大第三輪全掃。

## 7 返回格式
一句話結論；每條發現五行：哪兒／什麼錯／具體後果／怎麼修／指令與原樣輸出。附外包檢查、查閱檔案及未實跑限制；末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。

## 8 預算
讀取面＝git diff 06d6a8a HEAD、上輪本通道藥方及訂正字面量 git grep 全集。
返回長度＝20 行上限；CLI 新起同通道隔離會話作定點回驗，禁止全卡重掃。
