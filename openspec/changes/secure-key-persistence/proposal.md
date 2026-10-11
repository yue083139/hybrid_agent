# 安全金鑰持久化與固定本機資料位置

版本：v0.2
檔位：S（主密鑰保管、API 憑證與跨元件儲存）；主人：@yue083139；狀態：實作中，2026-10-11 負責人指示「開始實做」。
評審閉環否：提案紅隊與架構 v0.2 定點回驗均 CLEARED；測試與門禁綠否：合成 OS 探針通過，產品驗收未跑。
矩陣落點：eval/acceptance/matrix.yaml 新增 M-077～M-080，均 uncovered；不改既有覆蓋聲明。

1. 選受信任 OS 金鑰圈保管兩把獨立主密鑰，Windows 明確使用本機持久化／代價：同 OS 使用者可存取，換機需另行規劃／可被重開程序後無法解密合成資料證偽。
2. 選 OS 使用者資料目錄保存加密 API 金鑰庫與受管備份，不依工作樹或 cwd／代價：既有路徑須顯式移轉／可被切分支後指向不同金鑰庫證偽。
3. 選服務停止時顯式初始化／移轉，既有密文先驗證，金鑰缺失不得重建／代價：第一次設定需要一次本機 CLI／可被錯金鑰仍新增或覆寫原資料證偽。
4. 選每次寫入立即耐久保存，成功前確認，不等關閉服務才保存／代價：寫入延遲與故障回覆／可被已回成功的合成 API 金鑰在停止或重開後消失證偽。

## Why

負責人回報「會話金鑰不可用，未確認保存」並要求連同 API 金鑰立卡安全持久化。複核顯示目前 OS API 主密鑰存在、會話主密鑰未初始化；原倉 API 金鑰庫有 3 筆、功能工作樹金鑰庫 0 筆，不能把工作樹換路徑誤述為關閉時遺失。

## What Changes

- 同一 OS 使用者、同一電腦下，正常停止、強制終止、重新 make dev 與切換工作樹後使用同一資料位置及主密鑰。
- API 金鑰仍是 Fernet 密文 SQLite；會話仍是上一卡加密 Redis envelope，兩把主密鑰分離，均只在 OS 金鑰圈或明確環境來源。
- 固定使用者資料目錄，保留顯式絕對路徑 override；舊 repo/data/vault.db 只顯式移轉，不自動掃描或合併多份資料，不修改資料庫 schema。
- 初次設定由 CLI 顯式初始化；有資料卻缺失／錯金鑰時拒絕，不清空、不自動重建，不改用瀏覽器儲存或明文檔。
- 停止服務前沒有額外保存動作；只認已取得耐久確認的寫入。未回成功與已送出的雲端請求維持上一卡的未知結果語意。
- 設定頁提供固定的初始化／移轉操作說明與故障提示，API 金鑰欄送出後清空；不返回主密鑰或絕對資料路徑。

## Capabilities

### New Capabilities

- secure-key-persistence：穩定資料根、獨立金鑰生命週期、顯式設定／移轉及重啟驗收。

### Modified Capabilities

- credential-vault：跨工作樹持久資料根、既有資料缺失主密鑰不得重建、耐久保存後才回成功。

## Impact

config、master_key、vault、history_key／history_ops、Makefile 本機維運入口、設定頁與維運文件，新增 platformdirs==4.4.0；無 HTTP 契約或 SQLite schema 變更，contracts/ 與 migration 不改。
依賴 chat-history-persistence 分支 bacd6e0，以功能分支堆疊整合供開發，兩張卡分別驗收合入 dev，未宣稱依賴已在 dev。ADR-0004 已由負責人於 2026-10-11 指示「開始實做」批准。

## 驗收

探針：python probes/secure_key_persistence_probe.py --output .tmp/key-probe.json，期望所有 checks=true、passed=true、cleanup=passed；固定版依賴安裝與原樣證據見 verification.md。
產品永久驗收、真棧與完整 make gate 見 tasks.md；產品現在要＝負責人明確要求，代價是一次設定及顯式移轉，不增加雲端呼叫。真實金鑰與現有資料本輪只讀存在／數量，不移轉、不修改。
