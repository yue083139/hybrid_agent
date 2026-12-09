# Tasks v0.2（實作輪 2026-12-09：1～4 完成，5 待實作輪評審）

## 0. 提案期（本批）

- [x] 0.1 提案前探針 `probes/custom_instructions_probe.py`（SDK 系統欄位、規則層注入命中、判定鏈等級、占位符撞號），原樣輸出 `probes/results/2026-12-09-custom-instructions-probe.txt` 並入 design「探針實錄」
- [x] 0.2 四件套＋`contract-delta.md` v0.1；矩陣 M-160～M-169（uncovered，守門「計畫新增」）；`make gate-docs` 綠
- [x] 0.3 提案輪雙通道評審（紅隊 NOT CLEARED 1B/2M/2m、架構 NOT CLEARED 0B/2M/2m）；v0.2 依藥方改 design D1、D2、D3、D4、D5、D7、D8 與規格、契約差異、矩陣
- [x] 0.3a 藥方落點由開方 agent 回驗（自測不算）：v0.2 紅隊、架構兩通道回驗皆 CLEARED，提案定稿；採納架構建議，`test_local_then_cloud_context_has_no_instruction` 的假 Ollama 須回聲收到的 system 內容（見 2.3）
- [x] 0.4 確認 override-three-choices 已合入（契約 0.5.0）；未合入則與負責人議定順序（實作基底合入 feat/provider-controls @ b2e2343，含 override-three-choices；契約 0.8.0 → 0.9.0，見 19b08c3）

## 1. 契約與治理文件（先於實作）

- [x] 1.1 依 `contract-delta.md` 改 `contracts/openapi.yaml`（抬頭補批准註記照錄原話）；`uv run pytest ops/tests/test_contract_schema.py` 綠（19b08c3）
- [x] 1.2 `docs/secure-storage-operations.md` 新增「升版備份」段：版本 2、`vault.db.pre-v2-<時間戳>`、降版只能還原備份、刪除指令、刪除或更換金鑰與懷疑外洩時一併刪備份、`migrate-vault` 不搬備份；在既有「舊 API 庫移轉與回滾」段交叉引用
- [x] 1.3 訂正落全：`git grep -n -e "SCHEMA_VERSION" -e "user_version" -e "exposure_rules" -- :/` 逐點改或登記有意不改（原樣輸出貼 PR）（67 處，皆屬本卡改動、既有測試或 ADR-0005 敘述，無需另改；輸出貼 PR）

## 2. 先寫驗收（全部先紅）

- [x] 2.1 gateway `tests/test_custom_instructions_store.py`（D4、D10）：加密落地、GET no-store、1500／1501、空白 422、v0／v1 升 v2 並新建帶時間戳備份、`test_upgrade_never_reuses_stale_backup`、竄改列整庫不可用、未知欄位 422 不回顯、`test_upgrade_logs_backup_notice`；`tests/test_storage_ops.py` 增 `test_delete_vault_backup_rejects_other_names`、`test_migrate_vault_lists_backups`
- [x] 2.2 gateway `tests/test_custom_instructions_verdict.py`（D1、D8）：PUT 當場判定、快取命中零分類呼叫、名單變更重判、`test_failure_verdict_not_cached`、合法指示 CI06 判注入、`test_message_classification_excludes_instruction`、`test_instruction_verdict_does_not_change_message_level`
- [x] 2.3 gateway `tests/test_custom_instructions_egress.py`（D1、D2、D3、D5、D6、D7）：四種等級 × 雲端／本機（同口徑）；`test_message_mask_mark_masks_instruction`（會話與 `/v1/chat` 各一）、`test_deny_mark_withholds_instruction_even_with_override`；`test_local_answer_withholds_high_risk_instruction`、`test_local_then_cloud_context_has_no_instruction`（會話，PATCH 回雲端目標；假 Ollama 的回答須原樣回聲它收到的 system 內容，使 D7 退回「本機回答附原文」時本測試轉紅——實作前先以退回版跑一次確認會紅，輸出貼 PR）；`test_status_none_when_local_unavailable`；`test_literal_placeholder_in_instruction_not_restored`；`/v1/chat` 與會話路徑各一列「指示判定器拋例外／逾時／無法解析 ⇒ 轉接器系統欄位為空且全部參數不含指示」；訊息判定器故障且無有效覆寫 ⇒ 轉接器 0 次；覆寫不放行高危指示；占位符不相交且各自還原；三家系統欄位名；未附帶時呼叫參數與快照相同
- [x] 2.4 gateway `tests/test_custom_instructions_logging.py`（D9）：寫入 422、判定失敗、雲端失敗三路徑日誌不含指示任一連續 3 字
- [x] 2.5 web `SettingsPage.test.tsx`（D11 四種狀態、字數、刪除、storage 不含指示）、`ChatResult.test.tsx`（`WITHHELD`、`APPLIED_MASKED` 提示）
- [x] 2.6 跑一次確認 2.1～2.5 皆紅（原樣輸出貼 PR）（各段實作前於前一個 commit 上跑紅，原樣輸出貼 PR；檔名偏離見 design「實作落點與偏離」1）

## 3. 實作

- [x] 3.1 `vault.py`：`custom_instructions` 表、migration 1→2、帶時間戳 `pre-v2` 備份（online backup、驗證後才升版）、`validate_existing` 版本 2 白名單與逐列驗證；`storage_ops.py`：`delete-vault-backup`、`migrate-vault` 列出備份；升版成功記啟動日誌固定字樣＋備份路徑
- [x] 3.2 `rules.py`：`mask(..., reserved="")` 選填參數（預設行為不變）；`risk.classify`、`conversation_context.project` 與覆寫重算的訊息遮罩把指示原文放進 `reserved`
- [x] 3.3 新增 `instructions.py`：快取（判定失敗類不入）、每則標記字面值比對、`resolve_instructions(...) -> Attachment`（只帶文字與還原表，預設不附帶，外層例外一律不附帶）；`egress.dispatch` 在最終路由定下後算 `instructions_status`
- [x] 3.4 新增 `api/instructions.py`：GET／PUT／DELETE、no-store、稽核行
- [x] 3.5 `providers.py` 三家 `system` 參數；`ollama_client.answer(system=)`；`egress.dispatch` 收 `Attachment` 並合併還原表
- [x] 3.6 `app.py`、`api/conversations.py`：每則請求取指示、稽核行加 `instructions=`；`models.py` 加 `instructions_status`
- [x] 3.7 web：設定頁自訂指示區（不顯示升版備份）、`api.ts`、`ChatResult.tsx` 提示
- [x] 3.8 刪除提案前探針中的 `/api/status` 繞過段（c2）或保留並註明只供量測；`make gate-pr` 綠（c2 段保留並已註明只供量測）

## 4. 真棧實錄

- [x] 4.1（偏離：雲端替身、行程內真 FastAPI＋真 Ollama 11435，見 design 偏離 5；`probes/results/2026-12-09-custom-instructions-live.txt`） `make dev`＋本機 Ollama（停用雲端）＋真雲端供應商一家（真金鑰只經金鑰庫）：存 CI01（SAFE）、CI09（SENSITIVE）、CI10（HIGH_RISK）各送一則，記錄 `instructions_status`、回答是否遵循指示、gateway 日誌（只含允許欄位）；停掉 Ollama 再送一則記錄 `WITHHELD`
- [x] 4.2（舊版程式 4e0abc2 建版本 1 庫 → 升版 → 舊版程式還原備份可用 → 刪除指令；同上實錄） 升版實測：以 v1 金鑰庫副本啟動，確認 `vault.db.pre-v2-<時間戳>` 產生、啟動日誌固定字樣出現、金鑰與名單可用；以該備份回滾舊版可啟動；刪除指令刪掉備份

## 5. 實作輪評審與合入

- [ ] 5.1 實作輪雙通道（紅隊＋架構，上限 1 輪，只掃 diff），派單前 `Skill(review-dispatch)`；斷言清單取 design 各決策證偽欄
- [ ] 5.2 藥方由開方 agent 回驗；偏離 design 的決策回提案改稿，PR 首屏列「design 決策 → 實作落點」對照表
- [ ] 5.3 合併態全量 `make gate` 綠，報「都綠否」；提交訊息標 `[SECURITY]`；負責人終審
