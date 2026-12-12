# 任務
## 1. 先寫驗收
- [x] 1.1 `tests/test_context_projection.py`：跳脫後 email、歷史回答 email、名單框架字、單字母標記、標記覆寫、憑證覆寫、align 單元、逐列不對齊仍拋（修正前 17 紅）（M-200、M-201）
## 2. 實作
- [x] 2.1 `conversation_context.py`：`align()`、`aggregate_rules()`，首判與覆寫重算兩處
## 3. 驗證
- [x] 3.1 變異實錄（見 design）
- [x] 3.2 gateway 全量單元 1117 passed
- [ ] 3.3 雙通道評審（紅隊＋架構）——未派，待負責人
- [ ] 3.4 `make gate`（含 gate-eval 真 Ollama）——本環境無 Ollama，未跑
