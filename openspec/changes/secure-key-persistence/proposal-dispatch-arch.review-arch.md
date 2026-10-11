一句話結論：發現一個阻斷問題；資料根可覆寫、主密鑰名稱卻共用，按資料根上鎖無法阻止並行初始化覆寫金鑰，使已保存資料無法解密。

發現 1｜阻斷
  哪兒：openspec/changes/secure-key-persistence/design.md:21「D5」，並見 :18「D2」、:19「D3」
  什麼錯：初始化的互斥鎖（防止同時修改的鎖）綁定資料根，但被修改的 OS 主密鑰由同一使用者的所有資料根共用。
  會怎樣：使用者以不同覆寫目錄同時執行兩次初次設定，兩者可各自取得鎖並讀到金鑰不存在；後完成者覆寫先完成者的金鑰，先前服務已保存的 API 金鑰或會話便無法在重啟後解密。
  怎麼修：增加不隨資料根覆寫而改變的使用者層級主密鑰維運鎖，在鎖內重新檢查、生成及讀回金鑰，並協調服務啟動；補不同資料根並行初始化的永久負例。
  證據：`git grep -n '資料根 lock' -- :/` → `openspec/changes/secure-key-persistence/design.md:21:…獨占資料根 lock…`；`git grep -n 'master-key' -- :/openspec/changes/secure-key-persistence/design.md` → `…:18:…API hybrid_agent/master-key、會話 hybrid_agent/history-master-key 保持…`。指定 Python 的純記憶體合成模型依「兩者先讀缺失，再各自寫入及讀回」順序執行 → `init_a_readback_passed=True`、`init_b_readback_passed=True`、`distinct_root_locks_both_acquired=True`、`existing_master_replaced=True`、`prior_ciphertext_decryptable=False`；未接觸 OS 憑證，此模型驗證設計競態，不代表產品實跑。

外包檢查：派單斷言都有稿內文字落點，沒有把未決問句冒充決策；初始化故障、路徑拒絕與介面保密仍是待實作承諾，現有探針不能證明這些產品行為。矩陣保持未覆蓋，沒有假報產品驗收通過。

查驗限制：本輪核閱原樣探針及來源，未重跑 OS／ACL 探針、產品驗收或全量門禁；工作樹無修改。

我查閱的檔案：本卡 proposal、design、tasks、兩份 delta spec、verification；ADR 草案與既有 ADR、負責人裁定；驗收矩陣差異；兩份探針及三份本卡結果；既有 credential-vault 規格；master_key、vault、vault_secret、config 與入口引用；contracts/README.md、openapi.yaml；總體設計、紀律先例及 gateway 規範。另核閱 [Microsoft 憑證文件](https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentiala)、[keyring 文件](https://keyring.readthedocs.io/en/stable/)、[platformdirs 文件](https://platformdirs.readthedocs.io/en/stable/api.html)。

NOT CLEARED(1B/0M/0m)