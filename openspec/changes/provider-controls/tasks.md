# 供應商控制 v0.1 任務

## 1 提案與驗收
- [ ] 1.1 提案輪雙通道（紅隊＋架構）派單並收斂；契約差異屬負責人 2026-12-09「一次全部做完 全部批准」範圍，評審使契約形狀實質變化時先報負責人。
- [ ] 1.2 依序套用契約：待 override-three-choices（0.5.0）合入後，依 `contract-delta.md` 改 `contracts/openapi.yaml`、升 minor、抬頭補批准註記；`ops/tests/test_contract_schema.py` 加新 schema 驗證。
- [ ] 1.3 先寫永久驗收並記原碼紅燈：`services/gateway/tests/test_provider_controls.py`（M-150～M-158）、`test_architecture.py` 擴充（M-153）、`apps/web/src/ProviderControls.test.tsx`（M-159）。

## 2 gateway 實作
- [ ] 2.1 `provider_controls.py`：嚴格解析、出廠值與不可用態、原子寫入、`threading.Lock`、`snapshot()`、`require_enabled()`（D3、D4）。
- [ ] 2.2 `app.py` 啟動載入、`app.state.provider_controls`；`api/provider_controls.py` 的 GET／PUT（D6）。
- [ ] 2.3 `egress.py` 三入口加必填 `controls`，先檢查再 `get_secret`；`web_search` 取快照值；`probe_capabilities` 搜尋關時 `WEB_SEARCH_DISABLED`（D1、D5）。
- [ ] 2.4 呼叫點：`app.py:130`、`:138`、`:187`、`api/conversations.py:151`、`probes/cloud_model_capability_probe.py:18`；13 處測試呼叫補參數（proposal「Impact」清單）。
- [ ] 2.5 `history_errors.py` 加 `PROVIDER_DISABLED: 409`；`conversation_models.py` `ErrorCode` 加兩碼（D2）。
- [ ] 2.6 稽核行（D8）。
- [ ] 2.7 `test_architecture.py` AST 檢查與 `probes/architecture_mutation_probe.py` 擴充兩個變異，貼原樣輸出（D1）。

## 3 web 實作
- [ ] 3.1 `api.ts` 型別、解析（未知鍵或非布林即視為讀取失敗）與 GET／PUT。
- [ ] 3.2 `SettingsPage.tsx` 供應商區與搜尋開關、旁註文案（D7）。
- [ ] 3.3 `App.tsx`、`Conversations.tsx` 選單停用標示、送出停用與提示、不打停用者模型清單（D7）。

## 4 驗證與交付
- [ ] 4.1 矩陣 M-150～M-159 守門欄改實際測試路徑、狀態改 covered。
- [ ] 4.2 合併態全量 `make gate`，貼原樣輸出。
- [ ] 4.3 真棧實錄：`make dev` 下停用 OpenAI、關搜尋，以合成問題經 Claude 回答確認無來源區塊；開啟已存的 OpenAI 會話確認送出鈕停用。
- [ ] 4.4 實作輪雙通道評審並收斂，回填 proposal 首屏；負責人終審。
- [ ] 4.5 `make sync-agents`（若改到 `apps/web/CLAUDE.md` 或 gateway CLAUDE.md）。
