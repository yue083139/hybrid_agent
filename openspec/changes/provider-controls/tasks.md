# 供應商控制 v0.3 任務

## 1 提案與驗收
- [x] 1.1 提案輪雙通道（紅隊＋架構）派單並收斂；契約差異屬負責人 2026-12-09「一次全部做完 全部批准」範圍，評審使契約形狀實質變化時先報負責人。
  - 第 1 輪：紅隊 NOT CLEARED（0B/1M/2m）、架構 NOT CLEARED（0B/2M/2m），藥方落 v0.2（33b169c）
  - v0.2 回驗：紅隊 CLEARED、架構 NOT CLEARED（0B/1M/1m），藥方落 v0.3（e75c639）
  - v0.3 回驗：架構 CLEARED；提案定稿。實作待 override-three-choices 完成後從其分支接續（egress-routing MODIFIED 以其為底、契約排在 0.5.0 之後）
- [ ] 1.2 依序套用契約：待 override-three-choices（0.5.0）合入後，依 `contract-delta.md` 改 `contracts/openapi.yaml`、升 minor、抬頭補批准註記；`ops/tests/test_contract_schema.py` 加新 schema 驗證。
- [ ] 1.3 先寫永久驗收並記原碼紅燈：`services/gateway/tests/test_provider_controls.py`（M-150～M-158）、`test_architecture.py` 擴充（M-153）、`apps/web/src/ProviderControls.test.tsx`（M-159）。

## 2 gateway 實作
- [ ] 2.1 `provider_controls.py`：初值不可用態、嚴格解析、出廠值、`<data_dir>/settings/` 原子寫入（暫存檔先 `secure_file` 再 `os.replace`）、`threading.Lock`、`snapshot()`、`require_enabled(controls, provider) -> 快照`（取一次快照、檢查啟停、回傳快照；D1、D3、D4）。
- [ ] 2.2 `app.py` 啟動載入、`app.state.provider_controls`；`api/provider_controls.py` 的 GET／PUT（D6）。
- [ ] 2.3 `egress.py` 三入口加必填 `controls`，先檢查再 `get_secret`；`web_search` 取快照值；`probe_capabilities` 搜尋關時 `WEB_SEARCH_DISABLED`（D1、D5）。
- [ ] 2.4 呼叫點：`app.py:130`、`:138`、`:187`、`api/conversations.py:151`、`probes/cloud_model_capability_probe.py:18`；13 處測試呼叫補參數（proposal「Impact」清單）。
- [ ] 2.5 `history_errors.py` 加 `PROVIDER_DISABLED: 409`；`conversation_models.py` `ErrorCode` 加兩碼（D2）。
- [ ] 2.6 稽核行（D8）。followup（評審建議，順手做）：`/v1/chat` 與會話的覆寫稽核目前在 `dispatch` 之前就記 `route=CLOUD*`（`app.py:179`、`api/conversations.py:141`），遇停用時改記實際結果（`code=PROVIDER_DISABLED`），不留「已出境」的假紀錄。
- [ ] 2.7 `test_architecture.py` AST 檢查與 `probes/architecture_mutation_probe.py` 變異實錄（D1）。判據收緊為「呼叫轉接器的函式第一句即 `snapshot = require_enabled(controls, <該函式實際的 provider 變數>)`，且函式內不得另呼叫 `controls.snapshot(`」，`web_search` 只取回傳快照；變異至少四個且皆須轉紅：刪檢查、`controls` 補預設值、把 `require_enabled` 包進死分支（`if False:`）、改傳錯的 provider（如字面量 `"openai"`）。貼原樣輸出。

## 3 web 實作
- [ ] 3.1 `api.ts` 型別、解析（未知鍵或非布林即視為讀取失敗）與 GET／PUT。
- [ ] 3.2 `SettingsPage.tsx` 供應商區與搜尋開關、旁註文案（D7）。
- [ ] 3.3 `App.tsx`、`Conversations.tsx` 選單停用標示、送出與歷史輪重送鈕停用與提示、不打停用者模型清單（D7）。

## 4 驗證與交付
- [ ] 4.1 矩陣 M-150～M-159 守門欄改實際測試路徑、狀態改 covered。
- [ ] 4.2 合併態全量 `make gate`，貼原樣輸出。
- [ ] 4.3 真棧實錄：`make dev` 下停用 OpenAI、關搜尋，以合成問題經 Claude 回答確認無來源區塊；開啟已存的 OpenAI 會話確認送出鈕停用。
- [ ] 4.4 實作輪雙通道評審並收斂，回填 proposal 首屏；負責人終審。
- [ ] 4.5 核對 history-data-controls 最終規格：「刪除全部」不動 `<data_dir>/settings/`（design D3 跨卡依賴）。
- [ ] 4.6 `make sync-agents`（若改到 `apps/web/CLAUDE.md` 或 gateway CLAUDE.md）。
