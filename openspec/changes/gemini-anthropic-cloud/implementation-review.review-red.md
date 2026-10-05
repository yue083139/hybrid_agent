一句話結論：有兩個真問題；最嚴重的是 Gemini 解析異常可將完整金鑰寫入診斷輸出。

發現 1｜阻斷
  哪兒：`services/gateway/src/hybrid_gateway/providers.py:17`、`:204`
  什麼錯：SDK（供應商程式庫）的實際日誌命名空間未被封鎖，解析警告也未被隔離。
  會怎樣：上游異常回應含金鑰時，即使對話回固定錯誤，完整金鑰仍可能進入日誌或標準錯誤輸出。
  怎麼修：封鎖實際日誌命名空間並隔離解析警告，補永久洩漏負例。
  證據：指定 Python `-B .tmp/red_probe.py`，PYTHONPATH 指向受評 src 與 tests → `sdk_log_key_and_content=True`；`chat_error=PROVIDER_ERROR`；`sdk_warning=00000000000000000000000000000000 is not a valid FinishReason`。

發現 2｜重要
  哪兒：`services/gateway/src/hybrid_gateway/providers.py:158`、`:159`、`:196`
  什麼錯：Gemini SDK 把格式錯誤的模型分頁轉成空清單，轉接器將其視為正常結束。
  會怎樣：第二頁無法解析仍顯示連線成功，並使用第一頁模型繼續送出使用者內容。
  怎麼修：在 SDK 寬鬆轉換前驗證每頁原始結構；任一頁異常即回固定錯誤並禁止對話請求。
  證據：同一反例指令 → `invalid_page_connection=200 {"provider":"gemini","connected":true}`；`invalid_page_chat=200 route=CLOUD`；`invalid_page_calls=['GET', 'GET', 'POST']`。

驗證：受評來源定點測試一百五十七項通過；前端三十一項與暫存副本建置通過；本機 HTTP 探針各項通過。未呼叫真雲端。
外包檢查：派單斷言均有落點，未發現偽裝成斷言的問句；真帳號成功明列未跑，合成結果不能證明它。
我查閱的檔案：providers.py、app.py、models.py；新增供應商與端點測試、架構與故障測試；前端差異及新增測試；openapi.yaml、契約測試、驗收矩陣、design.md、HTTP 探針、依賴差異及相關 SDK 解析原始碼。
NOT CLEARED(1B/1M/0m)