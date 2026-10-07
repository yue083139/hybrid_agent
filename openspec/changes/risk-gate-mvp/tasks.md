# risk-gate-mvp — tasks（v0.4）

## 0. 實作前

- [x] 0.1 補核 design「業界對標」三項的官方文件並附連結與存取日期
- [x] 0.2a 負責人裁 design 未決 1（2026-10-03：接受誤擋）
- [x] 0.2 負責人批准 `contracts/openapi.yaml` v0.1 草案（design D10）——負責人 2026-10-03 原話「批准 contracts/openapi.yaml 草案」；實作時 1.2 照 D10 寫成檔，偏離 D10 即回本卡改稿（准入第 5 條）

## 1. 驗收先行

- [x] 1.1 `eval/acceptance/matrix.yaml` 新增 M-010 分級、M-011 遮罩不含原片段、M-012 故障不出境、M-013 單一咽喉點、M-014 延遲、M-015 評估集門檻、M-016 全域來源檢查、M-017 422 不回顯
- [x] 1.2 寫 `contracts/openapi.yaml` v0.1（含 `/v1/keys*`；欄位命名 N1–N9 見檔頭，負責人 2026-10-04 批准）
- [x] 1.3 寫評估集 `eval/risk-set/cases.jsonl`（全合成，筆數配比見 design D6）與 `ops/gate_eval.py`，`make gate-eval` 掛進 `make gate`
- [x] 1.3a 依 classifier-english-coverage D3 增加英文 40 筆（總數 180）、獨立英文敏感判 SAFE = 0 門檻；EH07 變異時總召回 98.97% 仍 FAIL。後續完整真模型已跑 180/180 但仍 FAIL，M-052 維持 uncovered。
- [x] 1.4 先寫失敗的測試與九列合併表驗收已落在 test_rules_masking.py、test_merge_routing.py、test_egress_failclosed.py、test_risk_endpoints.py、test_origin_guard.py、test_architecture.py 與既有提示詞／偵測器測試；端點實作前 9 errors，評估門禁實作前 1 error。

## 2. 規則層

- [x] 2.1 辨識器（D2 表逐列），身分證檢核碼、Luhn、統編關鍵字窗
- [x] 2.2 憑證命中即短路（D1）；遮罩成 `〔遮罩_n〕`（D9）

## 3. 本地模型層

- [x] 3.1 Ollama 用戶端（D5 參數）、逾時、錯誤、疑似截斷一律映射 `HIGH_RISK`（D4）
- [x] 3.2 啟動預熱與 `/readyz`
- [x] 3.3 隨機分隔標記與系統提示（D7）：匯入 `hybrid_gateway.classifier_prompt`（`build_request`、`parse_output`），不另寫提示詞字面量；注入偵測匯入 `hybrid_gateway.injection_guard`（`rule_hits`、`build_detect_request`、`parse_detect_output`，v0.4）；`marker_in_text` 判 HIGH_RISK 的合併表落點於 4.1 前寫死（`masked-prompt-tuning` 架構評審 followup，主人 @yue083139）

## 4. 合併、路由、介面

- [x] 4.1 合併表（D3，第 1a 列短路、第 2a 列呼叫 `classifier_prompt.is_inconsistent`、第 2b 列只在模型層 SAFE 時呼叫偵測器、第 4／5 列以偵測器回 false 為條件、逐塊判）、切塊（D8）
- [x] 4.2 `egress.dispatch()`、`vault_secret` 介面樁、假雲端轉接器、`HYBRID_HIGH_RISK_ACTION` 與 `LOCAL_UNAVAILABLE`（D10）
- [x] 4.3 遮罩還原；日誌過濾
- [x] 4.4 `POST /v1/classify`、`POST /v1/chat`、`GET /v1/settings`
- [x] 4.5 全域來源檢查中介層（D11）、422 處理器（D12）

## 5. 驗證

- [x] 5.1 架構測試兩次變異實錄（原樣輸出入 PR）
- [x] 5.2 `make gate` 全量（含 `gate-eval`）原樣輸出入 proposal「實錄結果」
- [x] 5.3 PR 首屏「design 決策 → 實作落點」對照表已在 PR #11；本次評估實跑 FAIL，未放寬參數／門檻，原模型效能由 classifier-model-size 接手

- [ ] 5.4 完整安全與延遲門檻全部通過，才能結清 D6 與出境上線驗收；既有 #16 follow-up，主人 @yue083139。

最新狀態（2026-10-07）：PR #11／#19 已交付風險 API 與呼叫端，三家真轉接器已由 PR #19／#20 接通。5.2 所需全量執行與實錄已由 PR #19 及後續搜尋卡補完（180/180、FAIL）；執行完成不等於門檻通過，因此新增 5.4 明列原 D6 尚未結清的驗收，保留本卡 active。原樣輸出與七項最新紅項見 proposal「全量執行補記」及收尾報告。
