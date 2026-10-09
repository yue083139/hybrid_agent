一句話結論：發現一個阻斷安全問題；照稿實作會讓逐則已辨識的敏感身分識別碼，在組裝上下文後以原文送往雲端。

發現 1｜阻斷
  哪兒：openspec/changes/chat-history-persistence/design.md:46–47；services/gateway/src/hybrid_gateway/rules.py:8；services/gateway/src/hybrid_gateway/egress.py:86
  什麼錯：方案只保留逐則高危結論，敏感內容的遮罩則完全依賴整體重新判定；但 JSON 序列化會改變辨識邊界，使已辨識的敏感內容漏遮罩。
  會怎樣：使用者或歷史助手訊息中的身分識別碼緊接換行時，換行跳脫後形成字母前綴，整體規則漏判；若模型回安全，原文便送往雲端。
  怎麼修：保留逐則敏感片段，以原文座標轉換建立全域遮罩，再合併整體判定；無法確認所有片段均被遮罩時禁止出境，並新增永久負例。
  證據：指定 Python 執行 `-B -` 合成程式：輸入 `'\nA100000000'`，以 `json.dumps([dict(role='user', content=text)], ensure_ascii=False)` 組裝；假分類模型回 `SAFE`、假注入偵測器回 `false`。實際 `classify` 輸出 `single_level=SENSITIVE single_spans=1`、`aggregate_level=SAFE aggregate_spans=0`、`aggregate_masked_contains_id=True`。再以假金鑰及假供應商執行實際 `egress.dispatch` → `single=SENSITIVE aggregate=SAFE route=CLOUD`、`fake_provider_calls=1 raw_id_sent=True`，退出碼 `0`；未呼叫雲端 API。

外包檢查：派單斷言均有稿內落點，沒有把未決問句冒充結論；但「已自對碼」只是重複結論與理由，沒有實跑證據。逐則加整體判定能保證遮罩的斷言，已被上述負例證偽。

其他實跑：指定 Python 執行 `-B -m pytest -q -p no:cacheprovider ops/tests/test_conversation_store_probe.py` → `4 passed in 0.06s`。全量門禁及 Docker 持久化探針未重跑，不宣稱通過。工作樹未修改。

我查閱的檔案：本卡 proposal、design、tasks、三份 specs、contract-delta.md／yaml、verification.md、兩份派單；ADR-0003；三份會話探針及結果；探針負例測試；Makefile；既有 risk、rules、classifier_prompt、injection_guard、egress、app、api_guard、架構測試，以及正式契約相關欄位；另已執行要求的「單則」「分頁」引用全集搜尋。

NOT CLEARED(1B/0M/0m)