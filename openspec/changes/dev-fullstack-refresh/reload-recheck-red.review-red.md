一句話結論：發現一個重要問題；同秒等長改檔後，gateway 雖已重啟，仍可能執行舊程式並宣告重載成功。

發現 1｜重要
  哪兒：ops/dev.py:364–371
  什麼錯：重啟未排除 Python 位元碼快取；快取以秒級時間及檔案大小判斷有效，無法辨識同秒等長修改。
  會怎樣：開發者快速修改後端程式時，服務顯示重載成功，實際仍執行修改前的邏輯，使修復失效。
  怎麼修：讓每次重啟使用獨立的位元碼快取目錄，並補上同秒等長改檔負例。
  證據：指定 Python 執行 `-B -` 合成真程序探針；暫存模組先產生快取，再等長改寫並將時間由 `1700000000100000000` 改為 `1700000000600000000`，呼叫 `GatewayReloader.poll()` → `source_state_changed=True, old_process_exited=True, new_process_started=True, before='old', after_restart='old', expected='new'`。

證據：指定 Python 執行 `-B -m pytest -q -p no:cacheprovider ops/tests/test_dev.py ops/tests/test_dev_fullstack.py ops/tests/test_process_group.py` → `37 passed, 1 skipped in 7.47s`。
證據：合成主流程分別注入重載啟動、就緒、安全儲存失敗 → 均退出失敗，並清理前端、本次 Ollama 與已建立的 gateway。

外包檢查：兩條斷言均有明確結論及實作落點，沒有問句或無落點斷言；完整專案真棧重載仍待主會話補跑，本輪不認綠。
我查閱的檔案：指定基線至本輪差異、指定符號引用全集；重點為 ops/dev.py、ops/tests/test_dev_fullstack.py、design.md 訂正與新增探針。未修改工作樹，未讀憑證，未呼叫雲端。
NOT CLEARED(0B/1M/0m)