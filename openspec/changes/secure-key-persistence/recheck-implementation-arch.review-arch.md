一句話結論：本輪定點回驗未發現真問題；額外索引與冷備份權限原藥方已修復，未發現淨回歸、修復失效或假綠掩蓋原病。

證據：明確指定副本原始碼路徑，以指定 Python 執行四份定點測試 → `38 passed, 1 skipped in 172.24s (0:02:52)`。
證據：獨立合成索引探針 → `nonunique_index=REFUSED`、`partial_index=REFUSED`、`cleanup=passed`。
證據：指定字面量全集已核對；`git status --short` → 無輸出，追蹤檔案未修改。

外包檢查：四條斷言均有實作落點；「請證偽」是檢驗要求，沒有未決問句或無落點斷言。

我查閱的檔案：修正 diff、上輪架構藥方；storage_paths、vault、vault_secret、storage_ops、history_ops、app 與會話故障接線；四份定點測試、conftest、新增探針及結果；指定字面量引用全集。未重讀四件套全文。

未實跑限制：符號連結建立因帳戶權限跳過；完整 Linux gateway、產品真棧、合併態門禁未跑。首次誤匯入原工作樹的測試結果未計入；未呼叫雲端或使用正式憑證。

CLEARED