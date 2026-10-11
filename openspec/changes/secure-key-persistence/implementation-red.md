## 0 抬頭
評審對象＝openspec/changes/secure-key-persistence 四件套 @ v0.2 與產品實作。
基線＝dev 3eaa062；開發依賴＝chat-history-persistence bacd6e0；本輪 commit＝2f7e87d..HEAD，請自行 git show；功能分支堆疊整合不代表依賴已合入 dev。
通道＝紅隊；約束＝禁改真實工作樹；禁呼叫真雲端、禁讀寫正式 OS 憑證或資料；可在隔離副本以合成資料驗證。
知識時點＝2026-10-11。

## 1 範圍
本輪＝全卡掃：v0.2 四件套＋實作＋現有門禁；不重審無關風險分類或會話契約取捨。
本卡至今全卡掃次數＝1；本次產品實作對碼，輪次上限按 S 檔。

## 2 斷言清單
A-1 | 結論＝預設資料根不依 cwd，危險路徑與 ACL 故障拒絕 | 稿內落點＝design.md:19「D3」、storage_paths.py:18「checked_path」 | 理由＝避免空庫與非專用儲存 | 已自對碼＝make gate gateway 512 passed, 1 skipped；reparse 負例不跳過 | 請證偽
A-2 | 結論＝gateway 與維運共用固定 profile lock，不依 data override，退出由 OS 釋放 | 稿內落點＝design.md:21「D5」、storage_lock.py:9、app.py:56 | 理由＝兩個 OS 金鑰名稱跨根共用 | 已自對碼＝kill_gateway_and_redis_recovers=true；test_gateway_holds_shared_lock_and_missing_vault_never_created 已納 gate | 請證偽
A-3 | 結論＝只讀啟動不重建；顯式初始化先驗密文再保留原值、Windows persist=2 並 read-back | 稿內落點＝design.md:21「D5」、storage_ops.py:37「ensure_key」、master_key.py:24 | 理由＝不能替換已存在主密鑰 | 已自對碼＝two_domains_initialized_readback=true、master_keys_unchanged=true；邊界定點 20 passed in 15.41s | 請證偽
A-4 | 結論＝API 同步 FULL、commit／close 成功後才回覆，故障固定 503 no-store | 稿內落點＝design.md:22「D6」、vault.py:44「connect」、app.py:114 | 理由＝不依 shutdown flush | 已自對碼＝api_value_decrypts_same_after_kill=true；test_write_failure_returns_fixed_503 commit／close 通過 | 請證偽
A-5 | 結論＝來源只讀完整驗 schema／密文、os.link 排他移轉，故障原庫可回滾 | 稿內落點＝design.md:23「D7」、storage_ops.py:177「migrate_vault」 | 理由＝不覆寫、不默默切空庫 | 已自對碼＝readonly_source_migration_recovers_same_key=true、migration_existing_target_refused=true、migration_interrupt_rollback_original_preserved=true | 請證偽
A-6 | 結論＝介面提供固定初始化說明且憑證不進瀏覽器持久儲存 | 稿內落點＝design.md:24「D8」、SettingsPage.tsx:80 | 理由＝不可用不得顯示已保存 | 已自對碼＝web Tests 61 passed (61)、gate-secrets 0 findings | 請證偽

## 3 上輪藥方落點
提案架構指出跨資料根鎖無法保護共享 OS 名稱 → design.md D5 與 ADR-0004 固定 profile 生命週期鎖；storage_lock.py:9、app.py:56、storage_ops.initialize／main 已實作，跨根 gateway 永久負例及實際 kill 重開通過。
請自行 git grep -n -e LifecycleLock -e key-lifecycle.lock -- :/ 求差集；所有產品檔已入庫。正式 .env 不修改不輸出；無倉外記憶檔修改。

## 4 有意不改
contracts/、SQLite migration/schema、Redis live volume、風險分類與 gate-eval 判定：本卡不改。歷史提案派單／回報保留當時未批准狀態。
M-077～M-080 保持 uncovered：待負責人本卡實測及合併態 gate，不假綠。Linux 原生真棧未實跑；Windows symlink 權限一項 skip，另有 reparse 負例。

## 5 未決呈裁
無技術未決。gate-eval 原樣 FAIL：warmup_not_ready / incomplete_or_invalid_results，qwen3:4b 未就緒；合入紅項交負責人，不請評審重新決定需求或部署。

## 6 退出條件
放行判據＝0 安全／產品／契約阻斷，重要問題有確定修復落點；覆蓋、文件漂移等 followup 不阻塞。
觸頂後只允許淨回歸、使原修復失效、假綠掩蓋原病阻塞；停止擴大派單。

## 7 返回格式
一句話結論；每條發現五行：哪兒／什麼錯／具體後果／怎麼修／指令及原樣輸出；標明未實跑與環境限制。
附外包檢查、查閱檔案；末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。

## 8 預算
讀取面＝四件套、git diff bacd6e0 HEAD 的本卡內容、storage 模組與啟動／API／前端接線、驗收及門禁現狀；合成探針報告作證據，勿呼叫實際雲端或正式資料。
返回長度＝60 行上限；新起隔離會話。
