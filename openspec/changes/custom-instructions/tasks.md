# Tasks v0.1

## 0. 提案期（本批）

- [x] 0.1 提案前探針 `probes/custom_instructions_probe.py`（SDK 系統欄位、規則層注入命中、判定鏈等級、占位符撞號），原樣輸出 `probes/results/2026-12-09-custom-instructions-probe.txt` 並入 design「探針實錄」
- [x] 0.2 四件套＋`contract-delta.md` v0.1；矩陣 M-160～M-169（uncovered，守門「計畫新增」）；`make gate-docs` 綠
- [ ] 0.3 提案輪雙通道評審（紅隊＋架構，上限 1 輪，由協調者派），結論與修訂回填本卡
- [ ] 0.4 確認 override-three-choices 已合入（契約 0.5.0）；未合入則與負責人議定順序

## 1. 契約與治理文件（先於實作）

- [ ] 1.1 依 `contract-delta.md` 改 `contracts/openapi.yaml`（抬頭補批准註記照錄原話）；`uv run pytest ops/tests/test_contract_schema.py` 綠
- [ ] 1.2 `docs/secure-storage-operations.md` 補「金鑰庫版本 2、`vault.db.pre-v2`、降版只能還原備份」
- [ ] 1.3 訂正落全：`git grep -n -e "SCHEMA_VERSION" -e "user_version" -e "exposure_rules" -- :/` 逐點改或登記有意不改（原樣輸出貼 PR）

## 2. 先寫驗收（全部先紅）

- [ ] 2.1 gateway `tests/test_custom_instructions_store.py`（D4、D10）：加密落地、GET no-store、1500／1501、空白 422、v0／v1 升 v2 與 `vault.db.pre-v2`、竄改列整庫不可用、未知欄位 422 不回顯
- [ ] 2.2 gateway `tests/test_custom_instructions_verdict.py`（D1、D8）：PUT 當場判定、快取命中零分類呼叫、名單變更重判、合法指示 CI06 判注入、`test_classifier_never_sees_instruction`、`test_instruction_verdict_does_not_change_message_level`
- [ ] 2.3 gateway `tests/test_custom_instructions_egress.py`（D2、D3、D5、D6、D7）：四種等級 × 雲端／本機；`/v1/chat` 與會話路徑各一列「指示判定器拋例外／逾時／無法解析 ⇒ 轉接器系統欄位為空且全部參數不含指示」；訊息判定器故障且無有效覆寫 ⇒ 轉接器 0 次；覆寫不放行高危指示；占位符不相交且各自還原；三家系統欄位名；未附帶時呼叫參數與快照相同
- [ ] 2.4 gateway `tests/test_custom_instructions_logging.py`（D9）：寫入 422、判定失敗、雲端失敗三路徑日誌不含指示任一連續 3 字
- [ ] 2.5 web `SettingsPage.test.tsx`（D11 四種狀態、字數、刪除、storage 不含指示）、`ChatResult.test.tsx`（`WITHHELD`、`APPLIED_MASKED` 提示）
- [ ] 2.6 跑一次確認 2.1～2.5 皆紅（原樣輸出貼 PR）

## 3. 實作

- [ ] 3.1 `vault.py`：`custom_instructions` 表、migration 1→2、`pre-v2` 備份、`validate_existing` 版本 2 白名單與逐列驗證
- [ ] 3.2 `rules.py`：`mask(..., reserved=())` 選填參數（預設行為不變）
- [ ] 3.3 新增 `instructions.py`：快取、`resolve_instructions(...) -> Attachment`（預設不附帶雲端，外層例外一律 `WITHHELD`）
- [ ] 3.4 新增 `api/instructions.py`：GET／PUT／DELETE、no-store、稽核行
- [ ] 3.5 `providers.py` 三家 `system` 參數；`ollama_client.answer(system=)`；`egress.dispatch` 收 `Attachment` 並合併還原表
- [ ] 3.6 `app.py`、`api/conversations.py`：每則請求取指示、稽核行加 `instructions=`；`models.py` 加 `instructions_status`
- [ ] 3.7 web：設定頁自訂指示區、`api.ts`、`ChatResult.tsx` 提示
- [ ] 3.8 刪除提案前探針中的 `/api/status` 繞過段（c2）或保留並註明只供量測；`make gate-pr` 綠

## 4. 真棧實錄

- [ ] 4.1 `make dev`＋本機 Ollama（停用雲端）＋真雲端供應商一家（真金鑰只經金鑰庫）：存 CI01（SAFE）、CI09（SENSITIVE）、CI10（HIGH_RISK）各送一則，記錄 `instructions_status`、回答是否遵循指示、gateway 日誌（只含允許欄位）；停掉 Ollama 再送一則記錄 `WITHHELD`
- [ ] 4.2 升版實測：以 v1 金鑰庫副本啟動，確認 `vault.db.pre-v2` 產生、金鑰與名單可用；以 `pre-v2` 回滾舊版可啟動

## 5. 實作輪評審與合入

- [ ] 5.1 實作輪雙通道（紅隊＋架構，上限 1 輪，只掃 diff），派單前 `Skill(review-dispatch)`；斷言清單取 design 各決策證偽欄
- [ ] 5.2 藥方由開方 agent 回驗；偏離 design 的決策回提案改稿，PR 首屏列「design 決策 → 實作落點」對照表
- [ ] 5.3 合併態全量 `make gate` 綠，報「都綠否」；提交訊息標 `[SECURITY]`；負責人終審
