# Tasks v0.2

## 0. 提案期（本批）

- [x] 0.1 提案前探針 `services/gateway/tests/test_settings_risk_action_probe.py` 實錄現況 (a)～(h)，16 passed，原樣輸出入 design「探針實錄」與 `probes/results/2026-12-09-settings-risk-action-probe.txt`
- [x] 0.2 四件套＋`contract-delta.md` v0.1；矩陣 M-130～M-138（uncovered，守門「計畫新增」）；`make gate-docs` 綠
- [x] 0.3 提案輪雙通道評審：紅隊 NOT CLEARED（0B/1M/1m）、架構 NOT CLEARED（0B/1M/2m）；v0.2 依藥方改稿（design「v0.2 返修對照」）
- [x] 0.3a 開方通道回驗 v0.2 藥方落點：紅隊、架構皆 CLEARED，提案定稿；附帶次要三條已寫入 design D1、D3、D7 與 M-132
- [ ] 0.4 負責人自查本機 `.env` 有無 `HYBRID_HIGH_RISK_ACTION`（proposal 未決 1）

## 1. 契約與文件（先於實作；排在 override-three-choices 合入 `dev` 之後）

- [x] 1.1 依 `contract-delta.md` 改 `contracts/openapi.yaml`，抬頭補批准註記；`ops/tests/test_contract_schema.py` 補斷言並附負例（刪 409 回應時紅）
- [x] 1.2 訂正落全：`git grep -n -e "high_risk_action" -e "HIGH_RISK_ACTION" -e "唯讀；寫入另立卡" -e "這裡僅供查看" -e "仍拒絕" -- :/` 逐點改或登記有意不改（`openspec/changes/archive/`、已合入卡的 design 為歷史紀錄不改）；README 第 50 行補「也可在設定頁修改；環境變數有設時鎖定」

## 2. 先寫驗收（全部先紅）

- [x] 2.1 `services/gateway/tests/conftest.py` 補 `monkeypatch.delenv("HYBRID_HIGH_RISK_ACTION", raising=False)`
- [x] 2.2 gateway `tests/test_risk_action_setting.py`：D1 `test_patch_persists_across_restart`、`test_patch_write_failure_keeps_old_value`；D2 `test_env_locks_setting`、`test_source_default_and_runtime`；D3 `test_corrupt_file_falls_back_to_block`（十案，含已存 `BLOCK` 後資料根不可用）、`test_no_lifespan_is_block`、`test_invalid_runtime_value_is_block`；D4 `test_patch_takes_effect_next_request`；D1 寫入失敗另含 `storage_available=False` 案；D5 `test_settings_audit_log_fields`；D6 `test_patch_rejects_foreign_and_non_json`、`test_patch_body_validation`
- [x] 2.3 gateway `tests/test_egress_failclosed.py` 增 `test_classifier_fault_zero_egress_under_both_actions`：`/v1/chat`、會話 × `LOCAL`／`BLOCK`（含 `FALLBACK`）× 判定器逾時 ⇒ 雲端 0 次
- [x] 2.4 gateway `tests/test_architecture.py` 增 `test_risk_action_single_source`，附變異實錄（暫存複本加回 `settings.high_risk_action` 讀取 ⇒ 紅）
- [x] 2.5 gateway：`test_ollama_target_ignores_block_setting`（依 override-three-choices D4）
- [x] 2.6 web 新增 `SettingsPage.test.tsx`、擴充 `api.test.ts`（D7）
- [x] 2.7 探針 `test_settings_risk_action_probe.py` 中 (b) 405、(g) ALLOW 回 500 兩條現況斷言屆時轉紅：改寫為新口徑或刪除；既有測試用預設 `Settings`、未以 `with` 使用 `TestClient` 且期待 `LOCAL` 者（lifespan 未跑 ⇒ `BLOCK`，design D3）逐條改寫；皆列於 PR「有意改寫」段；跑一次確認 2.2～2.6 皆紅（原樣輸出貼 PR）

## 3. 實作

- [x] 3.1 `storage_paths.DataPaths` 加 `settings`；lifespan `secure_directory`
- [x] 3.2 `runtime_settings.py`：`RiskActionSetting`（`current()`、`source`、`load()`、`update()`；快取初值 `BLOCK`／`FALLBACK`、讀檔驗證、原子寫、鎖、稽核）；lifespan 於 `secure_directory` 後呼叫 `load()`
- [x] 3.3 `app.py`：`app.state.risk_action`、lifespan 讀檔、`/v1/classify`、`/v1/chat` 改取值點；`GET`／`PATCH /v1/settings` 放在新檔 `api/settings.py`（實作輪回稿）
- [x] 3.4 `api/conversations.py`：`prepare_context` 改取值點
- [x] 3.5 `api/keys.py` `KeyMediaGuard` 擴及 `PATCH /v1/settings`
- [x] 3.6 web：`api.ts`（`Settings` 型別、`parseSettings`、`updateSettings`）、`SettingsPage.tsx`（D7）

## 4. 驗證與收尾

- [ ] 4.1 `make gate-pr` 綠；合入前合併態全量 `make gate` 綠
- [ ] 4.2 真棧實錄：`make dev` 起服務，設定頁改 `BLOCK` → 重啟 → 仍 `BLOCK`；手動把設定檔改壞 → 重啟 → 頁面顯示 `FALLBACK` 警示、高危請求被拒；原樣輸出與截圖貼 PR
- [x] 4.3 矩陣 M-130～M-138 轉 covered，守門改為實際檔名
- [ ] 4.4 實作輪對抗通道評審（上限 1 輪）；PR 首屏列「design 決策 → 實作落點」對照表

## 5. Followup（不阻塞）

- [ ] 5.1 設定檔布局對齊：provider-controls 卡原放 `<data_dir>/provider-controls.json`，協調者 2026-12-09 已指示該卡對齊到 `<data_dir>/settings/`；本卡不改。主人：@yue083139
- [ ] 5.2 `FALLBACK` 成因細分：現行契約 `high_risk_action_source` 只有 `FALLBACK` 一值，分不出「資料根不可用／另一程序持鎖」與「設定檔損毀」，設定頁暫用合併文案（design D7）；若要分開顯示，需另提契約差異加欄位或列舉值。主人：@yue083139
- [x] 5.3 （由 storage-isolation 卡處理）`storage_available` 混用：金鑰庫遷移未完成也會使其為假，高危處置連帶落 `BLOCK`（design D1）；實作輪若改用「資料根可用」專屬旗標，於 PR 記錄。主人：@yue083139
- [x] 5.4 （由 storage-isolation 卡處理）`secure_directory(paths.settings)` 與金鑰庫在同一個 `try`，設定目錄異常會連帶停用金鑰與會話（`app.py:76`「except VaultUnavailable:」）；另立卡拆開。主人：@yue083139
- [x] 5.5 （由 storage-isolation 卡處理）架構守衛 `test_architecture.py:88`「def risk_action_reads(root):」只抓 `.high_risk_action` 屬性，`getattr`、`model_dump` 或把值寫死傳給 `classify` 都抓不到；另立卡改為掃 `classify` 的第三個參數。主人：@yue083139
