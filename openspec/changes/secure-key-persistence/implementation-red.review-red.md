一句話結論：有一個阻斷問題；既有金鑰庫檔案的寬鬆權限未被拒絕，其他本機使用者可修改密文，讓已刪除的憑證重新被採用。

發現 1｜阻斷
  哪兒：services/gateway/src/hybrid_gateway/vault.py:46；services/gateway/src/hybrid_gateway/app.py:61
  什麼錯：啟動只驗證父目錄的存取控制清單，Windows 上未驗證既有金鑰庫檔案本身的權限，授予 Everyone 完全控制的檔案仍被接受。
  會怎樣：共用電腦上的其他使用者可讀取並改寫該檔案；若保存過舊密文，便可在擁有者刪除金鑰後回填，使服務再次採用已刪除的憑證。
  怎麼修：在啟動與開啟金鑰庫前驗證檔案擁有者及權限，拒絕額外讀寫者，並加入寬鬆檔案權限與刪除後密文回填的永久負例。
  證據：設定受評副本的 `services/gateway/src` 為 `PYTHONPATH`，以指定 Python 執行 `-B -u .tmp/red_probe.py`；探針僅操作暫存合成資料，原樣輸出：
  ```text
  acl_exit=0
  everyone_full_control=True
  wide_file_acl_gateway_keys_http=200
  delete_key_http=204
  deleted_key_replay_configured=True
  everyone_full_control_after_start=True
  ```

外包檢查：派單中的六條均為可證偽斷言，沒有未決問句；但「ACL 故障拒絕」沒有既有金鑰庫檔案權限的實作落點，目錄權限通過不能證明檔案安全。

實跑：受評副本 gateway 測試通過五百一十四項、一項跳過；儲存與故障零出境定點測試通過七十一項、一項跳過。憑證、繁體中文與規範同步門禁皆通過，追蹤檔案未修改。

未實跑：前端測試缺少已安裝依賴；正式 OS 憑證、產品強制終止真棧、Linux 真棧及合併態全量門禁未跑。既存探針報告僅查閱，不認作本輪通過。

我查閱的檔案：本卡四件套、驗證紀錄、ADR、維運文件與驗收矩陣；儲存、主密鑰、金鑰庫、啟動、API、會話維運模組及相關測試；設定頁、瀏覽器儲存接線、產品探針與門禁腳本。

NOT CLEARED(1B/0M/0m)