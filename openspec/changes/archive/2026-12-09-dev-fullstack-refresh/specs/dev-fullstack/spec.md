# dev-fullstack-refresh v0.1

## Purpose

讓本機開發者以一條指令取得目前原碼的前後端畫面與服務，並在改檔後自動刷新；啟動結果包含本機依賴與核心端點的可用性，服務失敗時明確停止且保留持久資料。

## ADDED Requirements

### Requirement: 單一全棧開發入口
系統 SHALL 以 make dev 啟動最新前端與可自動重載的後端，提供固定本機熱更新入口，並使用目前設定的 gateway 埠代理 API。
#### Scenario: 前後端修改生效
- WHEN 開發者執行 make dev 並修改前端或後端原碼
- THEN 前端熱更新入口呈現新畫面，後端重新載入，且不需另外執行 make dev-web
#### Scenario: 原產物過期
- WHEN dist 含舊版前端且執行 make dev
- THEN 啟動前重新建置目前原碼，不能把舊產物當成最新畫面

### Requirement: 依賴及故障管理
系統 SHALL 驗證本機依賴、金鑰庫、會話與前端代理，失敗不得回報全棧就緒，且只清理本次建立的開發程序，不刪持久資料。
#### Scenario: 依賴或埠故障
- WHEN 建置失敗、埠占用、儲存不可用或子服務提前退出
- THEN make dev 回傳失敗並清理本次程序，保留既有服務與資料
#### Scenario: 本機來源代理
- WHEN 使用者經熱更新入口存取金鑰或會話 API
- THEN 正常本機來源通過同源保護，未允許的 Origin 仍被拒絕
