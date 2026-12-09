一句話結論：有 1 個阻斷問題；提案把 Ollama 列為一般開發的非必要依賴，但現有 `make dev` 啟動流程必須備妥並預熱 Ollama，照稿實作會讓診斷與啟動行為互相矛盾。

發現 1｜阻斷  
  哪兒：`proposal.md:20`、`design.md:8`、`spec.md:17`；現況在 `Makefile:17-18`、`ops/dev.py:158-175`  
  什麼錯：稿件將 Ollama 分為評估門禁專用，並要求缺少時不阻止一般 `make dev`；但目前啟動流程會呼叫 `Bootstrap.prepare()`，檢查 Ollama、必要時啟動它，並確認分類模型已就緒。  
  會怎樣：開發者缺少 Ollama 時，`make doctor` 可能把一般開發判為可用，但 `make dev` 仍會在啟動期間失敗；若前置診斷照稿放行，便無法履行「在啟動任何子程序前指出必要依賴問題」的驗收。  
  怎麼修：先定明 Ollama 是否為目前全棧開發的必要依賴，再同步修改提案、設計、規格與 M-085 驗收，使分類符合實際啟動路徑；若要讓它成為選用項，需明確設計無 Ollama 時的啟動行為。  
  證據：`rg -n 'ollama|Redis|Docker|npm|node|uv' ops/dev.py Makefile ops/gate_eval.py` → `Makefile:17` 描述 `make dev` 備妥 Redis／Ollama；`ops/dev.py:158-175` 顯示啟動時檢查 Ollama、必要時啟動，並驗證分類模型。另 `ops/dev.py:30-38` 顯示找不到 Ollama 時直接失敗。

外包檢查：A-2 將「OpenSpec CLI 為文件專用、Ollama 為評估專用」當作已核實結論，但這只描述了提案中的分類，沒有對應到現有 `make dev` 的 Ollama 必要流程；附上的探針輸出只列出工具是否可用，不能證明這些工具對啟動是否必要。A-1 的探針也只報告暫存目錄與執行檔狀態，沒有核實診斷安全性或各工具的用途分類。

我查閱的檔案：`AGENTS.md`；提案四件套；`eval/acceptance/matrix.yaml` 的 M-085；`Makefile`；`ops/dev.py`；`ops/tests/test_dev.py`；`ops/gate_eval.py`；探針腳本及其輸出。  
末行：NOT CLEARED(1B/0M/0m)