一句話結論：有兩個真問題；最重者會讓移轉後保存另一家供應商金鑰時，悄悄刪除原有金鑰。

發現 1｜阻斷
  哪兒：services/gateway/src/hybrid_gateway/vault.py:71、services/gateway/src/hybrid_gateway/storage_ops.py:182
  什麼錯：既有資料庫驗證未檢查索引，會接受額外的唯一索引，也就是限制欄位值不得重複的資料庫規則。
  會怎樣：操作者移轉含末四碼唯一限制的舊庫後，保存相同末四碼的另一家金鑰會成功，但原供應商金鑰被替換寫入機制刪除。
  怎麼修：驗證索引及唯一限制僅符合原有結構，拒絕額外限制，並加入移轉後跨供應商寫入不丟資料的永久負例。
  證據：指定 Python 執行 `-B -` 合成探針：建立原庫、執行 `CREATE UNIQUE INDEX extra_last4_unique ON api_keys(last4)`、驗證及移轉，再保存同末四碼的 Gemini 金鑰 → 原樣輸出：
  `extra_unique_index=ACCEPTED`
  `migration=SUCCEEDED`
  `configured_after_gemini_put=['gemini']`
  `cleanup=passed`

發現 2｜重要
  哪兒：services/gateway/src/hybrid_gateway/history_ops.py:82、services/gateway/src/hybrid_gateway/history_ops.py:121
  什麼錯：冷備份直接使用設定路徑及舊目錄檢查，未經本卡共用的安全路徑與存取權限檢查。
  會怎樣：操作者指定權限過寬的備份目錄時，備份仍被標示完成，其他帳號可取得加密會話備份；同一路徑卻會被 gateway 拒絕。
  怎麼修：冷備份入口共用安全路徑及專用目錄權限檢查，無法保證時在複製資料前拒絕。
  證據：指定 Python 執行 `-B -` 合成探針，以模擬 Docker 複製測試目錄 → 原樣輸出：
  `secure_directory=REFUSED`
  `cold_backup=SUCCEEDED`
  `backup_complete=True`
  `post_backup_acl=REFUSED`

外包檢查：派單六項斷言皆有可核對落點，「請證偽」是檢驗要求，沒有將未決方案外包；但完整結構驗證及危險路徑拒絕的斷言，被上述探針證偽。

實跑：指定 Python 的 `-B -m pytest -q -p no:cacheprovider`，涵蓋三份儲存測試 → `27 passed, 1 skipped in 38.74s`。跳過項為 Windows 建立符號連結權限；未實跑完整門禁、Linux 原生真棧或正式 OS 憑證探針，未呼叫雲端。

我查閱的檔案：本卡 proposal、design、tasks、兩份 delta spec、verification；對應正式規格、ADR-0004、contracts/openapi.yaml；storage、master_key、history_key、vault、config、app、會話與金鑰 API、history_ops；三份儲存測試及測試隔離設定；設定頁與測試、維運文件、產品探針及結果、驗收矩陣、Makefile；指定範圍差異及鎖字面量引用全集。

首次索引探針清理失敗；修正測試連線關閉後重跑成功。首次殘留目錄的清除指令被工具政策拒絕，未宣稱已清除；受評產品檔案無修改。

NOT CLEARED(1B/1M/0m)