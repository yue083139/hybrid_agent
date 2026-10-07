一句話結論：實作符合 D1～D3，未發現產品行為錯、安全漏洞或契約違背；架構通道放行。

A-1：_anthropic_text 僅將合法 text 按序串接，thinking／redacted_thinking 只檢查必要欄位而不輸出。
A-2：未知、工具、欄位錯誤與非 end_turn 拒絕；外層非空及完整金鑰檢查保留；請求 body、transport、dispatch 無行為改動。
實跑：provider 78 項通過；架構／故障零出境 46 項通過；合成探針輸出 `success / thinking_excluded=true / clients_closed=true`。
首次組合測試為 `115 passed, 9 errors`，9 項皆因預設 pytest 暫存目錄權限；改用受評樹外的 workspace 暫存目錄後相關46項全綠。
外包檢查：未外包、未呼叫真雲端、未修改受評工作樹；測試暫存僅在受評樹外建立。
查閱：基線至 HEAD 的 providers、provider 測試、探針 diff，四件套 D1～D3 及相關架構／fail-closed 測試。
CLEARED
