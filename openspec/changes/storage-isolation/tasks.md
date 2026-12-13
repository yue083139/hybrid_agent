# 任務 v0.2
## 1. 先寫驗收
- [x] 1.1 `tests/test_storage_isolation.py`：三組失敗矩陣、三個寫入端點、零出境負例、正例（修正前 4 failed）（M-220、M-221）
- [x] 1.2 `tests/test_architecture.py`：匯點守衛＋17 種繞法＋5 種轉交者改寫＋例外綁定（M-222）
## 2. 實作
- [x] 2.1 `app.py` lifespan 分三組；`settings_available` 旗標
- [x] 2.2 三個設定寫入端點改看 `settings_available`；兩支既有測試的持鎖模擬改設新旗標
## 3. 驗證
- [x] 3.1 變異實錄（見 design 末節）
- [ ] 3.2 `make gate-pr`
- [x] 3.3 雙通道評審（提案＋實作合併 1 輪）：架構 CLEARED 0B/0M/3m、紅隊 CLEARED 0B/0M/3m；次要全落（見 design 末節）
- [ ] 3.4 `make gate`（含 gate-eval 真 Ollama）——雲端容器無 Ollama，由負責人跑
- [x] 3.5 回寫 settings-risk-action tasks 5.3～5.5 指向本卡
- [x] 3.6 評審次要落點：守衛收緊、`test_refused_writes_never_reach_disk`／`test_allowed_writes_do_reach_disk`、舊稿改寫
