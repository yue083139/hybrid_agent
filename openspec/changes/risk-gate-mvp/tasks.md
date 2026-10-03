# risk-gate-mvp — tasks（v0.1）

## 0. 實作前

- [ ] 0.1 補核 design「業界對標」三項的官方文件並附連結與存取日期
- [ ] 0.2 負責人批准 `contracts/openapi.yaml` v0.1 草案（design D10）

## 1. 驗收先行

- [ ] 1.1 `eval/acceptance/matrix.yaml` 新增 M-010 分級、M-011 遮罩不含原片段、M-012 故障不出境、M-013 單一咽喉點、M-014 延遲、M-015 評估集門檻
- [ ] 1.2 寫 `contracts/openapi.yaml` v0.1
- [ ] 1.3 寫評估集 `eval/risk-set/cases.jsonl`（全合成，筆數配比見 design D6）與 `ops/gate_eval.py`，`make gate-eval` 掛進 `make gate`
- [ ] 1.4 先寫失敗的測試：規則層各辨識器正負例、合併表（D3）每列、四種故障情境（D4）、切塊（D8）、遮罩還原與日誌（D9）、架構測試（D10）

## 2. 規則層

- [ ] 2.1 辨識器（D2 表逐列），身分證檢核碼、Luhn、統編關鍵字窗
- [ ] 2.2 憑證命中即短路（D1）

## 3. 本地模型層

- [ ] 3.1 Ollama 用戶端（D5 參數）、逾時與錯誤一律映射 `HIGH_RISK`（D4）
- [ ] 3.2 啟動預熱與 `/readyz`
- [ ] 3.3 分隔標記與系統提示（D7）

## 4. 合併、路由、遮罩

- [ ] 4.1 合併表（D3）、切塊（D8）
- [ ] 4.2 `egress.dispatch()`、假雲端轉接器、`HYBRID_HIGH_RISK_ACTION`
- [ ] 4.3 遮罩與還原（D9）；日誌過濾
- [ ] 4.4 `POST /v1/classify`、`POST /v1/chat`

## 5. 驗證

- [ ] 5.1 架構測試變異實錄（在 `app.py` 加匯入 ⇒ 轉紅，原樣輸出入 PR）
- [ ] 5.2 `make gate` 全量（含 `gate-eval`）原樣輸出入 proposal「實錄結果」
- [ ] 5.3 PR 首屏「design 決策 → 實作落點」對照表，自報偏離
