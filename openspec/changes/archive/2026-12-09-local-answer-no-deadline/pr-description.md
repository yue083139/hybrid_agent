檔位：S
評審閉環否：提案及實作紅隊、架構均 CLEARED。
測試與門禁綠否：make gate-pr 全綠；make gate 紅在 gate-eval；服務恢復後 180 筆重跑仍有 4 筆敏感判 SAFE、1 筆遮罩殘留漏判，負責人原話「可合」，依裁定合併；門禁仍紅。
負責人裁定原文：「可合」（已知服務恢復後 gate-eval 紅燈）。
矩陣落點：M-084/M-085。
待辦主人：@yue083139；服務恢復後完整評估仍未過；負責人已裁「可合」，分類漏判與遮罩門檻由 @yue083139 承接後續。

本地長回答超過 30 秒便回 LOCAL_UNAVAILABLE。取消本地 answer 的 read timeout，分類及 metadata 仍 30 秒；完整判定與 started 耐久確認後，純本地及高危本地降級解除會話 240 秒總期限。每 60 秒 CAS 耐久續期既有 300 秒保留，不改會話 revision；續期失敗、取消與刪除停止生成，服務重啟後仍依既有 unknown 語意禁止重播。

真棧合成長回答 240.899 秒成功保存，9,235 字、8 次耐久寫入、revision=3、雲端零呼叫。後端 548 passed（1 skipped）、ops 136 passed（1 skipped）、前端 61 passed。完整紀錄見 verification.md。

決策對照：D1 → ollama_client.py _call/answer；D2 → api/conversations.py chat；D3 → history.py renew/run_with_lease；D4 → chat HistoryError 與兩子任務 finally 收尾。無偏離。

產品現在需要：使用者已證實錯誤，明確要求本地回答移除期限；代價為可長期占用模型及每分鐘一次密文續期。

未改契約、分類模型／提示詞、雲端期限與路徑、金鑰或資料格式；保留連線／送出／pool 30 秒。產出走 feature 分支合回 dev；推送由負責人執行，原工作樹尚未套用。
