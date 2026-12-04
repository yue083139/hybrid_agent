# dev-environment-doctor — 開發環境診斷與啟動前檢查 v0.2

檔位：**B**；主人：@yue083139。產品現在需要：上一卡實錄有 34 個 Windows ACL 暫存目錄初始化錯誤、`openspec` CLI 缺失及 Ollama 評估未就緒；現行 `make dev` 也依賴 Ollama、Redis／Docker 與前端套件。本卡讓開發者先看見各工作流的實際阻塞條件，不把環境紅項誤認為產品失敗或門禁通過。

選擇以唯讀 `make doctor` 分別回報 `dev`、`gate-pr`、`gate-eval` 前置狀態／代價是檢查清單須跟工作流同步／可由各類缺依賴替身測試證偽。
選擇把 Ollama 與 Redis／Docker、Node 前端套件列入 `make dev` 條件；Ollama 可用安全本機服務或本機啟動器滿足／代價是未安裝本機模型時 `make dev` 仍可能下載及預熱／可由無安全服務且無啟動器仍顯示可啟動證偽。
選擇 `make dev` 在建置或啟動服務前執行 `dev` profile 檢查／代價是缺少可修復依賴時提早停止／可由阻塞依賴仍啟動子程序證偽。
選擇診斷不自動安裝、改 ACL、下載模型、啟停服務或刪資料，且不包裝任何 gate 的退出狀態／代價是修復需開發者執行／可由系統狀態被診斷改變或失敗 gate 顯示成功證偽。

矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-086（啟動前置診斷正確分級、可操作提示、唯讀且不假綠）。

## Why

上一卡 `risk-rules-extended` 記錄 `make gate-pr` 有 34 個 Windows ACL 暫存目錄初始化錯誤；`gate-eval` 因 Ollama 未就緒停止；`gate-openspec` 因 CLI 不在 PATH 未執行。這些狀態應在執行長時間工作前被辨識，並給出不誤導的修復方向。

本機探針：`python probes/dev_environment_doctor_probe.py`；原樣輸出見 `probes/results/dev-environment-doctor-probe.txt`。探針使用 Python `tempfile` 測試建立、寫入與清理；用 `uv python find 3.12` 實測專案直譯器查找；Ollama 啟動器搜尋與 `ops/dev.py` 相同，包含 Windows `LOCALAPPDATA/Programs/Ollama/ollama.exe` 後備路徑，並只向 loopback `/api/status` 發唯讀 GET。此結果只描述目前執行環境，不代表其他開發者機器狀態。

## 範圍與驗收

- 新增唯讀 `make doctor`，對照現行 `Makefile`、`ops/dev.py` 與門禁目標，分別列出 `dev`、`gate-pr`、`gate-eval` 的依賴狀態。`make dev` 的必要項包含可用 Python 3.12+ 專案執行環境、uv 及其快取可寫、Node 與 Vite／TypeScript 套件、可用 Redis（或預設埠無 Redis 時 Docker daemon 可用）、安全本機 Ollama 服務或可讀取的啟動器檔案、Python 暫存路徑；Ollama 服務不安全時阻塞。
- `make dev` 在建置前執行 `dev` profile 檢查；發現已知阻塞時列出項目與修復命令並以非 0 結束。模型未安裝時顯示既有啟動流程可能下載及預熱，不在診斷期間下載或預熱。
- `gate-pr` 缺 OpenSpec CLI 等對應前置時只標示該 profile 阻塞，不阻止 `make dev`；`gate-eval` 需安全本機 Ollama 服務，服務檢查不取代模型及評估門檻驗收。診斷不代表任何門禁通過，原門禁命令及退出碼維持不變。
- 輸出不得包含環境變數值、金鑰、使用者原文或原始例外；診斷不得修改 ACL、安裝套件、下載模型、啟停服務或刪除既有資料。暫存路徑與 uv 快取可寫性檢查只建立並清除各自唯一的短暫探針目錄。
- 驗收：Python 暫存目錄建立／寫入／清理通過時顯示通過，注入任一失敗時非 0 並指出精確項目；缺少 OpenSpec CLI 只阻塞 `gate-pr` profile，不阻塞 `dev`；缺少安全 Ollama 服務且無本機啟動器，或既有 Ollama 的雲端未停用時阻塞 `dev`；`make dev` profile 失敗不執行建置或啟動 Docker、Ollama、gateway、Vite 子程序；原 gate 失敗退出碼不被包裝成成功。
- 矩陣永久探針：`ops/tests/test_doctor.py`，另由 `ops/tests/test_dev.py` 驗證必要檢查失敗時零子程序啟動；完整 `make gate-pr` 驗證回歸。

## 不在範圍

不修復 Windows 權限、不自動安裝缺少工具、不下載或預熱模型、不改分類器或評估門檻、不更改憑證／資料路徑、不將依賴不可用降級為通過、不修改正式執行環境的啟動流程。
