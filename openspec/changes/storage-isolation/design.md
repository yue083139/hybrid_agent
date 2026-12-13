# 設計 v0.1

## 現況
- 修正前 lifespan 把鎖、資料根、金鑰庫目錄、備份目錄、遷移標記、設定目錄放在同一個 `try`，任一拋 `VaultUnavailable` 即 `storage_available=False`、`vault=None`、`settings_folder=None`。
- 設定三個寫入端點（`api/settings.py`、`api/provider_controls.py`、`api/device_fit.py`）以 `available=state.storage_available` 判可寫；`update()` 另檢 `folder is None`。
- 金鑰只從金鑰庫取（`vault_secret.py:14`「if vault is None:」拋 `VaultUnavailable`），`vault=None` 時任何雲端目標都拿不到金鑰。

## D1：啟動檢查分三組
- 資料根組：`lock.acquire()`、`settings.storage_paths`、`secure_directory(paths.root)`。失敗 ⇒ `storage_available=False`、`vault=None`、`settings_folder=None`（同修正前）。
- 設定組：`secure_directory(paths.settings)`。失敗 ⇒ 只有 `settings_folder=None`；設定照 settings-risk-action D3 落 `BLOCK`／`FALLBACK`，provider-controls 為不可用態（雲端目標 503）。
- 金鑰會話組：`secure_directory(paths.vault.parent)`、`secure_directory(paths.backups)`、遷移未完成標記、`prune_backups`。失敗 ⇒ `storage_available=False`、`vault=None`；設定照常讀。
- 為何遷移未完成時讓設定照常：遷移工具 `storage_ops.migrate_vault` 只搬 `vault.db`，設定檔不在遷移範圍；而金鑰庫為 `None` 時雲端目標拿不到金鑰，設定讀回 `LOCAL` 也不會讓任何內容出境（高危處置只在 `LOCAL`／`BLOCK` 之間，兩者皆不出境）。
- 證偽：`test_vault_group_failure_keeps_saved_settings`（遷移標記、備份目錄兩案：設定讀回 `LOCAL`／`RUNTIME`、金鑰 503、會話拒絕；修正前 2 failed）；`test_settings_folder_failure_keeps_vault_and_conversations`（設定 `FALLBACK`、金鑰 200、會話 201；修正前 failed）；`test_lock_held_disables_everything`（資料根組邊界不變）；`test_healthy_start_positive`（正例）。

## D2：設定寫入改看 `settings_available`
- `app.state.settings_available = settings_folder is not None`，於 lifespan 載入前設定；`create_app` 初值為 `False`（未跑 lifespan 時設定目錄未經檢查）。
- 三個寫入端點改傳 `available=state.settings_available`。旗標的實際作用是**放行**：金鑰會話組失敗時不再拒絕設定寫入。**拒絕**設定目錄不可用時的寫入，實際靠 `update()` 內的 `folder is None` 檢查，以及其後 `write_atomic(None / …)` 拋例外被同一個 `try` 轉為 503 這兩道；變異實錄顯示旗標恆真、或連 `folder is None` 也拿掉，皆仍 503（不紅），所以旗標不能算拒絕面的防線。
- 跨程序單一寫者不變：另一程序拿不到鎖 ⇒ 資料根組失敗 ⇒ `settings_available=False`。
- 既有兩支測試（`test_patch_write_failure_keeps_old_value`、`test_write_failure_503_keeps_value` 的 `storage_unavailable` 案）原以 `storage_available=False` 模擬另一程序持鎖，改設 `settings_available=False`；同情境的真實路徑由 `test_lock_held_disables_everything` 以 `LifecycleLock.acquire` 拋例外直接驗證。
- 證偽：`test_vault_group_failure_keeps_saved_settings` 斷言遷移未完成時三個寫入皆 200；`test_settings_folder_failure_keeps_vault_and_conversations` 與 `test_lock_held_disables_everything` 斷言三個寫入皆 503。

## D3：守衛改掃匯點
- `test_architecture.py`「def classify_action_violations(root):」：`classify` 第三參數（或 `action=`）、`prepare_context` 第四參數只能是 `X.risk_action.current()`（無引數）；`**kwargs`、`*args`、改名匯入、把函式當值引用皆判紅。
- 有意例外（綁檔名與形狀）：`instructions.py` 寫死 `"BLOCK"`（指示判定只取等級、不用路由）；`conversation_context.py` 的 `prepare_context` 把自己的 `action` 參數原樣轉交。
- 舊守衛 `risk_action_reads` 保留（多一道，不衝突）。
- 證偽：`test_classify_action_guard_mutations` 13 種繞法各自判紅；`test_classify_action_guard_allows_known_shapes` 例外換檔或換值即紅。

## 零出境負例
- `test_vault_group_failure_still_zero_egress`：遷移未完成、備份目錄不可用兩案，安全內容與判定器故障皆零出境。
- `test_settings_folder_failure_conversation_zero_egress`：設定目錄不可用＋判定器故障，會話路徑零出境。
- 既有 `test_egress_failclosed.py` 未改。

## 有意不改
- `history_purge` 測試的 `storage_available=False`：該測試驗會話清除不受儲存旗標影響，與設定無關。
- `docs/secure-storage-operations.md`「服務停用」：仍成立於金鑰庫與會話；設定不在遷移範圍，不另加註。

## 變異實錄（`tests/test_storage_isolation.py`、`test_risk_action_setting.py`、`test_device_fit_setting.py`、`test_architecture.py` 合跑，基準 125 passed）
- D2 回退（寫入端點改回 `storage_available`）：4 failed。
- D1 回退半邊（設定組失敗時連帶 `storage_available=False`、`vault=None`）：2 failed。
- D1 回退另半邊（金鑰會話組失敗時連帶 `settings_folder=None`）：2 failed。
- D3 守衛放寬（任何寫死值都放行）：5 failed。
- D2 旗標恆真：125 passed（不紅）；旗標恆真＋拿掉 `update()` 的 `folder is None`：前三檔 81 passed（不紅）。原因見 D2：拒絕面由 `update()` 內的例外轉換守住，旗標只管放行面。
