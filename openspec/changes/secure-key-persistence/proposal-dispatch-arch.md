## 0 抬頭
評審對象＝openspec/changes/secure-key-persistence 四件套 @ v0.1、ADR-0004 草案及驗收矩陣；無正式契約變更。
基線＝dev 3eaa06231c228782396b010ac355fc415c3d591e；本輪 commit＝3eaa062..HEAD，自己 git show。通道＝架構；不告知其他通道結論。禁改真實工作樹、禁真雲端 API、禁讀寫正式 OS 憑證／資料；僅隔離合成試驗。知識時點＝2026-10-11。

## 1 範圍
全卡掃：四件套＋ADR／矩陣＋探針／現有金鑰入口與規範。此前全卡掃 0 次，這是 S 檔提案定稿輪，不冒充產品實作已完成。

## 2 斷言清單
A-1 | 結論＝受信任 OS 儲存保持兩把獨立主密鑰，Windows 本機持久；不造 DPAPI 自訂檔或瀏覽器明文 | 稿內落點＝design.md:17「D1」、18「D2」 | 理由＝保留原金鑰與限定本機，不把 OS 帳號內程序當不同租戶 | 已自對碼＝two_master_domains_survive_process_restart=true、machine_local_persistence=true、wrong_master_rejected=true | 請證偽
A-2 | 結論＝固定資料根、明確絕對 override，拒絕連結／網路路徑；Redis live volume 不換 | 稿內落點＝design.md:19「D3」 | 理由＝原倉 3 筆而新工作樹 0 筆，問題是預設路徑分裂，不先假定關閉造成遺失 | 已自對碼＝path_independent_of_worktree=true；vault root row_count=3／feature row_count=0，產品根規則尚未實作 | 請證偽
A-3 | 結論＝只顯式初始化及採用；有密文無 key 拒絕，正常啟動不重建，環境明確來源失效不 fallback | 稿內落點＝design.md:21「D5」、22「D6」 | 理由＝缺失不能換新鑰破壞原資料；兩階段中斷保留已有有效 key | 已自對碼＝vault_master_present=True、history_master_present=False；九項合成 checks=true，bootstrap 故障產品驗收仍 uncovered | 請證偽
A-4 | 結論＝API 每次耐久保存後回成功；顯式舊庫移轉保留來源、不覆寫目的地，未完成不啟用空庫 | 稿內落點＝design.md:22「D6」、23「D7」 | 理由＝停止服務不是保存時機，不自動選擇或合併多份敏感 store | 已自對碼＝api_ciphertext_survives_process_restart=true、sqlite_backup_integrity=true、atomic_publish_preserves_ciphertext=true、existing_destination_not_overwritten=true；損毀負例 passed=false、exit=1 | 請證偽
A-5 | 結論＝專用根 ACL 限本使用者／SYSTEM／Administrators，設定頁只固定指引而不回秘密或絕對路徑 | 稿內落點＝design.md:20「D4」、24「D8」 | 理由＝不改祖先 ACL、不以 plaintext 補故障；既有 HTTP 契約保留 | 已自對碼＝protected_acl=true、principals_match=true；no_plaintext_in_probe_files=true，UI／Linux 產品驗收待做 | 請證偽

## 3 上輪藥方落點
無；本卡首次提案。不是前卡新一輪評審。前卡依賴 bacd6e0 獨立存於另一 feature 工作樹，本卡不搬產品碼、不用其 gate-eval 豁免。

## 4 有意不改
正式 contracts/、主規格、SQLite schema、產品程式及所有真實 OS 金鑰／.env／記憶檔不改；原 API 3 筆只讀數量不解密。前卡與歷史驗收保持原樣。M-077～M-080 為 uncovered，不以原型探針假報產品 covered。

## 5 未決呈裁
無技術未決；我傾向採納 D1～D8 與 ADR-0004 | 負責人批准及前卡合入前阻塞產品實作 | 呈負責人，評審不代裁。維持故障拒絕，不增加暫時放行。

## 6 退出條件
0 產品行為錯／安全漏洞／契約違背；覆蓋窄、文件漂移、判據嚴度列 followup 不阻塞。S 檔總上限兩次全卡掃；提案開方由同通道定點回驗，不新增全卡輪。

## 7 返回格式
一句話結論；每項五行：哪兒 file:line／什麼錯／具體後果／怎麼修／證據（指令→原樣輸出）；列外包檢查與查閱檔案；末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。不要派子代理。

## 8 預算
讀取面＝四件套、ADR、矩陣、原樣探針及來源、現有 master_key／vault／config／credential-vault spec。最多 60 行。新起獨立隔離會話，不以探針通過宣告真產品或全量門禁通過。
