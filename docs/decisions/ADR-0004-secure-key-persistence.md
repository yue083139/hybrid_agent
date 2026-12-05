# ADR-0004：固定資料根與安全金鑰生命週期

版本：v0.2
狀態：已批准，2026-10-11 負責人指示「開始實做」；卡 secure-key-persistence，S 檔，主人 @yue083139。

## 背景

既有 OS API 主密鑰仍在，原倉 API 庫 3 筆、新工作樹 0 筆；會話主密鑰未初始化。不能把資料路徑分裂誤報為服務關閉時遺失。

## 決策

1. 受信任 OS 儲存保管兩把獨立主密鑰；Windows persist=2，本機持久不跨機漫遊，名稱沿用既有來源。
2. 使用穩定 OS 使用者資料根保存 API 密文及會話受管備份；Redis live volume 不變。顯式絕對 override 保留，拒絕網路與連結路徑。
3. 固定 OS 使用者生命週期鎖不依資料根 override，維運與新版 gateway 共用排他鎖；同時只准一個本機 gateway，退出由 OS 釋鎖。正常啟動只讀 key；空儲存才可顯式初次設定，既有資料先完整驗金鑰，缺失或錯誤不得重建。
4. 每次寫入成功前完成耐久確認，不依 shutdown hook；舊庫只由操作者指定來源作顯式不覆寫移轉，保留原資料可回滾。

細節、所有決策證偽及界線見 openspec/changes/secure-key-persistence/design.md。HTTP 契約與 SQLite schema 無變更（卡 `block-review-rules` 於 vault.db 新增 `exposure_rules` 表與 `user_version`，見 ADR-0005）；這份提案不批准改真實資料或憑證。

## 代價

一次本機設定及既有庫顯式移轉；同 OS 帳號程序與管理員仍在信任邊界，跨機還原另卡。受管目錄權限只改新建專用根，不改祖先或其他應用目錄。
