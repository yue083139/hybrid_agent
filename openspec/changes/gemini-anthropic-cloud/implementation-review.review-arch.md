一句話結論：發現一個阻斷問題；並行 Gemini 請求會使警告隔離失效，讓上游夾帶的金鑰或原文進入診斷輸出。

發現 1｜阻斷
  哪兒：`services/gateway/src/hybrid_gateway/providers.py:141`
  什麼錯：警告過濾器是程序共用狀態，卻跨非同步等待暫時修改；較早完成的請求會還原另一請求仍依賴的過濾器。
  會怎樣：使用者同時送出兩則 Gemini 問題時，後完成請求解析畸形回答，可能將上游夾帶的敏感內容寫入標準錯誤輸出。
  怎麼修：初始化時持續封鎖 SDK 模組警告，避免跨等待暫時還原全域狀態，並新增交錯完成的並行負例。
  證據：指定 Python 執行 `-B -`，標準輸入以合成 transport 控制兩次 POST 交錯完成 → `first_answer=synthetic-answer`、`second_error=PROVIDER_ERROR`、`warning_count=1`、`key_exposed=True`、`private_text_exposed=True`。
  證據：原樣警告 → `00000000000000000000000000000000synthetic-private-text is not a valid FinishReason`。

外包檢查：三條斷言均有實作落點，未見以問句代替決策；既有循序驗收未證明並行警告隔離。
驗證：指定 Python 執行 provider、endpoint、architecture、failclosed 與契約 pytest → `159 passed in 20.25s`。
探針未通過：HTTP 探針因副本缺前端建置檔，在 `probes/remaining_cloud_http_probe.py:78` → `assert client.get("/").status_code == 200`、`AssertionError`。
我查閱的檔案：指定 diff、兩層元件 AGENTS.md、新增驗收、HTTP 探針、openapi.yaml、contract-delta.md、design.md、verification.md 差異，以及 SDK 警告來源與相關字面量全集；`openspec/specs/` 在副本不存在。
NOT CLEARED(1B/0M/0m)