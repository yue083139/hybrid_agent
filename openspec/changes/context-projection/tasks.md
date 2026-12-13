# 任務
## 1. 先寫驗收
- [x] 1.1 `tests/test_context_projection.py`：跳脫後 email、歷史回答 email、名單框架字、單字母標記、標記覆寫、憑證覆寫、align 單元、逐列不對齊仍拋（修正前 17 紅）（M-200、M-201）
## 2. 實作
- [x] 2.1 `conversation_context.py`：`align()`、`aggregate_rules()`，首判與覆寫重算兩處
## 3. 驗證
- [x] 3.1 變異實錄（見 design）
- [x] 3.2 gateway 全量單元 1117 passed
- [x] 3.3a 實作輪紅隊：NOT CLEARED 0B/1M/1m；M-1（MASK_ALL 少遮）藥方＝逐列字面值紅色併入整列遮罩＋負例（拿掉即 2 failed），m-1 列 followup
- [x] 3.3b 架構通道（全卡掃）：NOT CLEARED 0B/0M/1m；m＝MASK_ALL 整列遮罩新路徑在規格無落點，藥方＝規格補條文與「Falcon」情境；另訂正版本號抬頭。輪次已用完（S 檔 2 輪）
- [ ] 3.4 `make gate`（含 gate-eval 真 Ollama）——本環境無 Ollama，未跑
