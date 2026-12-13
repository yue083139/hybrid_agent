# 任務 v0.1
## 1. 先寫驗收
- [x] 1.1 `tests/test_storage_isolation.py`：三組失敗矩陣、三個寫入端點、零出境負例、正例（修正前 4 failed）（M-220、M-221）
- [x] 1.2 `tests/test_architecture.py`：匯點守衛＋13 種繞法＋例外綁定（M-222）
## 2. 實作
- [x] 2.1 `app.py` lifespan 分三組；`settings_available` 旗標
- [x] 2.2 三個設定寫入端點改看 `settings_available`；兩支既有測試的持鎖模擬改設新旗標
## 3. 驗證
- [ ] 3.1 變異實錄（見 design 末節）
- [ ] 3.2 `make gate-pr`
- [ ] 3.3 雙通道評審（提案＋實作合併 1 輪，見 PR）
- [ ] 3.4 `make gate`（含 gate-eval 真 Ollama）——雲端容器無 Ollama，由負責人跑
- [ ] 3.5 回寫 settings-risk-action tasks 5.3～5.5 指向本卡
