一句話結論：本輪定點回驗未發現真問題；探針假綠修復、瀏覽器偏好恢復及失效模型回退均通過實跑。

證據：指定 Python 加 `-B -m pytest -q -p no:cacheprovider services/gateway/tests/test_model_capability_probe_cli.py` → `6 passed`。
證據：另注入雙項成功但帶 failure、outcome 失敗及缺欄位 → 全部退出碼為一。
證據：暫存副本執行 Vitest（前端測試工具）→ 原有八項通過；加入重載移除手選模型及三家偏好隔離負例後，`10 passed`。
證據：指定 `git grep -n -e savedModel -e saveModel -e failed_or_incomplete -- :/` 已跑；`git diff --exit-code` 與 `git status --short` 無輸出。
環境限制：副本直接執行 Web 測試曾回 `MODULE_NOT_FOUND`；已在暫存副本使用既有依賴完成實跑，未呼叫雲端 API。

外包檢查：三條斷言都有具體落點，未發現把未決問句或無落點主張交給評審裁定；無主力禁止送出的斷言按保存模型失效情境解讀。

我查閱的檔案：指定差異內檔案、指定字面量全集，以及直接依賴的 App.tsx、ModelSelection.test.tsx、api.ts、package.json、vite.config.ts、cloud_model_capability_probe.py；未擴大全卡掃描。

CLEARED