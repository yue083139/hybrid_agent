一句話結論：有兩個真問題；最重的是父程序先退出時漏清子程序，可能留下本次啟動的服務占用資源。

發現 1｜重要
  哪兒：ops/dev.py:204
  什麼錯：清理函式見父程序已退出便直接返回，未清理仍存活的子程序。
  會怎樣：開發者遇到啟動器先退出時，模型 runner 或 gateway 子程序可能繼續占用記憶體與服務埠。
  怎麼修：建立可獨立於父程序存活狀態清理的程序容器，Windows 可使用關閉時終止整組程序的 Job Object。
  證據：指定 python.exe -B - 執行隔離合成父子程序，父程序退出後呼叫清理 → `parent_exit=0`、`child_alive_after_cleanup=True`；實驗子程序已清除。

發現 2｜次要
  哪兒：probes/dev_startup_preview.py:31
  什麼錯：合成雲端拒絕函式建立例外時漏傳必要的 HTTP 狀態。
  會怎樣：驗收者操作供應商模型清單或連線測試時，收到伺服器內部錯誤，無法辨認夾具刻意拒絕雲端。
  怎麼修：建立拒絕例外時補上服務不可用狀態。
  證據：指定 python.exe -B - 擷取並執行 HOOK、呼叫 blocked_cloud → `TypeError: DispatchFailure.__init__() missing 1 required positional argument: 'status'`

外包檢查：四條斷言皆有程式落點；父子程序收到相同環境變數不能證明拒絕函式可正常執行。
實跑：定點測試十六項通過；另五種合成故障皆未啟動 gateway。
我查閱的檔案：本卡全部 diff、config.py、ollama_client.py、storage_ops.py、storage_paths／storage_lock 接線、master_key.py、history_key.py、egress.py、app.py、conversation_store_probe.py。
未實跑：真 Ollama、下載、預覽服務及全量門禁；未讀正式 `.env`，未修改受評檔案。
NOT CLEARED(0B/1M/1m)