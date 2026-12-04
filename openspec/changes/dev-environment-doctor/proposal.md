# dev-environment-doctor — 開發環境診斷與啟動前檢查 v0.1

檔位：**B**；主人：@yue083139。產品現在需要：上一卡實錄有 34 個 Windows ACL 暫存目錄初始化錯誤、`openspec` CLI 缺失及 Ollama 評估未就緒；本卡要讓開發者能先看懂阻塞原因與修復方式，不把環境紅項誤認為產品失敗或門禁通過。

選擇提供唯讀 `make doctor`，逐項檢查開發必需工具與目錄可讀寫性／代價是維護一份檢查清單／可用缺工具、唯讀目錄與 ACL 故障替身測試證偽。
選擇 `make dev` 在啟動前執行必要項檢查並印出下一步／代價是原本可延後發現的缺依賴會提前阻止啟動／可由缺依賴仍啟動或就緒時仍報錯證偽。
選擇以分類結果列出「必要／選用／門禁專用」狀態與明確修復指令，不自動安裝、改 ACL、刪資料或啟動服務／代價是修復需開發者執行／可由診斷造成系統變更或輸出洩漏秘密證偽。
選擇 `make gate-eval`／`make gate-openspec` 保留各自的真實退出狀態，診斷只提供前置建議／代價是整體門禁仍須分項執行／可由 `make doctor` 將缺服務或 CLI 標成通過證偽。

矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-085（啟動前置診斷正確分級、可操作提示、唯讀且不假綠）。

## Why

上一卡 `risk-rules-extended` 記錄 `make gate-pr` 有 34 個 Windows ACL 暫存目錄初始化錯誤；`gate-eval` 因 Ollama 未就緒停止；`gate-openspec` 因 CLI 不在 PATH 未執行。這些狀態應在執行長時間工作前被辨識，並給出不誤導的修復方向。

本機探針：`powershell -NoProfile -ExecutionPolicy Bypass -File probes/dev_environment_doctor_probe.ps1`；原樣輸出見 `probes/results/dev-environment-doctor-probe.txt`。本次環境暫存目錄寫入／清理通過；uv、Python、Node、npm 可用；OpenSpec CLI 與 Ollama 不在 PATH。該探針只記錄目前執行環境，不代表其他開發者機器狀態。

## 範圍與驗收

- 新增 `make doctor`，檢查 Python／uv、Node／npm、必要專案路徑及暫存目錄建立／寫入／清理；OpenSpec CLI 與 Ollama 分別標為文件／評估門禁專用，不列作一般開發啟動必要條件。
- `make dev` 僅在必要前置檢查失敗時停止，指出檢查項、失敗原因及可執行的修復命令；成功才進入既有啟動流程。
- 輸出不得包含環境變數值、金鑰、使用者原文或例外中的敏感內容；診斷不得修改 ACL、安裝套件、啟動／停止服務或刪除既有資料。
- 驗收：`make doctor` 正常環境逐項列狀態並退出 0；模擬缺少必要工具、暫存目錄不可寫、清理失敗時非 0 並指出精確項目；選用工具缺少只顯示提示，不回報門禁通過；`make dev` 前置失敗時不啟動子程序；`make gate-eval` 和 `make gate-openspec` 的原始退出碼不被包裝成成功。
- 矩陣永久探針：`ops/tests/test_doctor.py`，另由 `ops/tests/test_dev.py` 驗證必要檢查失敗時零子程序啟動；完整 `make gate-pr` 驗證回歸。

## 不在範圍

不修復 Windows 權限、不自動安裝缺少工具、不改分類器或評估門檻、不更改憑證／資料路徑、不將依賴不可用降級為通過、不修改正式執行環境的啟動流程。
