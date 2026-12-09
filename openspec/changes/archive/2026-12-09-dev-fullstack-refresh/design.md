# dev-fullstack-refresh v0.1

## Context

gateway 原供應 dist，make dev 原只準備 Ollama 與啟動 gateway。官方對標：Vite https://vite.dev/config/server-options、Uvicorn https://www.uvicorn.org/settings/；採用既有工具，不引入新框架。
倉外探針先行：node probes/dev_fullstack_vite_probe.mjs，原樣輸出見 probes/results/dev-fullstack-vite.json：
```json
{"vite":"8.3.2","proxy_http":200,"host_rewritten":true,"origin_preserved":true,"hmr_http":200}
```
Host 改寫不會改 Origin，必須在 gateway 程序環境加入固定本機 Vite Origin；不修改全域白名單。

## Goals / Non-Goals

提供單一全棧開發生命週期，測試各通路並分別報成功／失敗。正式 gateway 仍使用 dist；本卡不改憑證來源、初始化與出境鏈。

## Decisions

D1：啟動前重建 dist，另起 Vite 5173 供 HMR；後端由開發主程序每 250 ms 比較 src 的 Python 檔案時間及新增／移除，變動時先關閉整個原 gateway 程序樹再起新程序，重新檢查就緒及安全儲存。每次用 -B 與獨立 UUID pycache_prefix，既不寫位元碼也不讀舊位置，避開同秒等長改檔的 .pyc。屬取捨：輪詢成本、無快取匯入成本與重啟短暫斷線；8000 僅保證啟動時最新快照，5173 為持續熱更新入口。Uvicorn --reload 在實測 Windows owned process 中偵測改檔後仍未替換 worker，不能採用其 console Ctrl+C 重啟；不修改第三方套件。
D2：直接以 Node 執行已安裝 Vite CLI，建置前確認依賴；不自動 npm install。屬取捨：缺依賴提示 make web-install，不讓啟動偷偷改 lockfile。
D3：先檢查兩個服務埠，拒絕借用別人的 gateway／Vite；以 spawn_owned 管理 build、gateway、Vite，任一退出停止其餘本次程序。屬取捨：避免跨工作樹生命週期鎖與誤用舊服務；既有 Ollama 不清理。
D4：Redis 連線不存在且使用預設 16379 時執行既有 compose up -d，再以 RedisBackend 檢查；非預設埠需操作者準備。屬取捨：持久 Docker 服務保留，不執行 down 或刪 volume；不相容既有服務直接失敗。
D5：gateway 就緒後檢查 /readyz、/v1/settings、/v1/keys、/v1/conversations，Vite 入口及代理亦檢查；失敗輸出固定文案，不輸出 key 或例外原文。屬取捨：未初始化時明確提示既有 storage_ops init，不自動生成或移轉憑證。
D6：啟動不自動呼叫供應商；顯式真棧驗收使用合成問題測模型清單、連線、單輪與多輪，僅刪驗收新建會話。屬取捨：雲端驗收可能計費，但負責人此次明確要求跑通所有通路；失敗保留原行為，不放寬分類器。
證偽落點：D1/D2/D3 → ops/tests/test_dev.py 及真棧前後端改檔驗收；D4/D5 → 同檔負例與 make dev 端點驗收；D6 → probes/results/dev-fullstack-runtime.json，成功須有 CLOUD 路由，降級 LOCAL 不當作雲端成功。

## Risks / Trade-offs

- 既有金鑰失效或模型品質使通路失敗 → 固定回報，不修改資料或繞過風險判定。
- 本機 5173 已使用 → 啟動前拒絕，使用者停止原程序後重試；Vite strictPort 禁止默默換埠。
- Windows Store Python 路徑重新導向 → 提示 make codex-venv，維持安全路徑驗證。

## Migration Plan

切換到功能分支執行 make dev。回滾時回到原分支，停止新流程後再啟動；持久資料根與 Redis volume 沿用。無技術未決。
