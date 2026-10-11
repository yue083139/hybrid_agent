一句話結論：有兩個重要問題；錯誤金鑰仍能新增會話，會使恢復正確金鑰後的整份會話列表無法讀取；完成寫入未確認也會被重試路徑宣告成功。

發現一｜重要
  哪兒：services/gateway/src/hybrid_gateway/history.py:130；openspec/specs/persistent-conversations/spec.md:55
  什麼錯：新增會話未驗證既存資料是否能由目前金鑰解密，錯誤金鑰仍可寫入成功。
  會怎樣：操作者誤設格式有效的金鑰後新增會話，儲存會混入不同金鑰的密文；恢復原金鑰後，列表遇到新會話便整體拒絕，使用者無法從會話欄恢復舊對話。
  怎麼修：新增前驗證既存會話的金鑰與資料有效性，任一失敗即拒絕寫入，並永久保留錯金鑰新增的負例。
  證據：指定 Python 執行 `-B -` 合成 API 程式，以 MemoryBackend 保存會話、換成另一個 Fernet 金鑰、讀取及新增、恢復原金鑰後列出 → `wrong_key_existing_read=503 HISTORY_CORRUPT`、`wrong_key_create=201`、`restored_original_key_list=503 HISTORY_CORRUPT`。

發現二｜重要
  哪兒：services/gateway/src/hybrid_gateway/history.py:194；services/gateway/src/hybrid_gateway/api/conversations.py:106；openspec/changes/chat-history-persistence/contract-delta.md:56
  什麼錯：完成狀態寫入後耐久確認失敗，重試只讀取完成狀態便成功返回，沒有重新取得耐久確認。
  會怎樣：使用者先看到未確認保存，按同請求重試後卻收到成功，介面清除草稿；服務仍未證明回答已耐久保存，違背批准的保存承諾。
  怎麼修：完成結果回放前，以原密文條件寫入並取得同連線耐久確認；失敗繼續回固定錯誤，且不得重新生成。
  證據：指定 Python 執行 `-B -` 合成 API 程式，設定 `backend.unknown_at = backend.writes + 3`，連續提交相同請求 → `unacknowledged_completion_first=503 HISTORY_UNAVAILABLE`、`unacknowledged_completion_replay=200 completed`、`replay_additional_writes=0`。

外包檢查：派單斷言皆為可證偽結論，沒有把未決問句交給評審；金鑰故障拒絕與耐久保存均有稿內落點，但上述實作路徑未落實。兩項屬新增產品行為與契約不符，並非重新爭論既定取捨。

驗證：相關後端驗收全部通過；架構邊界及變異負例全部通過。上述額外合成實驗揭露現有綠燈未涵蓋的故障路徑，未呼叫真雲端、未修改受評檔案。
證據：指定 Python 執行 `-B -m pytest -q -p no:cacheprovider`，五份會話驗收 → `45 passed in 8.71s`；架構驗收 → `10 passed in 0.69s`。
前端測試未實跑：`npm --prefix apps/web test -- Conversations.test.tsx --pool=threads --maxWorkers=1` → `'vitest' is not recognized as an internal or external command, operable program or batch file.`；全量門禁及真 Redis 探針本輪未重跑。

我查閱的檔案：本卡 proposal、design、tasks、全部 delta specs、contract-delta、verification；正式 OpenAPI 與相關主規格；持久會話 ADR、紀律先例及維運文件；gateway 新實作與五份永久驗收、既有來源防護／出境咽喉／架構門禁；web 會話實作與驗收；Redis Compose、產品探針與原樣結果；指定差異及兩個訂正字面量的全倉引用。

NOT CLEARED(0B/2M/0m)