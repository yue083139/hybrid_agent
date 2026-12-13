# 設計 v0.2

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
- `app.state.settings_available = settings_folder is not None`，於 lifespan 載入前設定；`create_app` 初值為 `False`。正式程式裡旗標與 `update()` 內的 `folder is None` 判斷等價（兩者同真同假），留著是為了讓測試能在執行中注入「失去寫入資格」的狀態；它不是獨立防線。
- 三個寫入端點改傳 `available=state.settings_available`。**放行面**（金鑰會話組失敗時設定可寫）來自端點不再看 `storage_available`，不是來自新旗標。**拒絕面**（設定目錄不可用、持鎖、未跑 lifespan）靠 `update()` 內的 `folder is None` 與其後 `None / 檔名` 拋例外被同一個 `try` 轉為 503。實作輪評審指出拒絕面原本沒有測試釘住「不呼叫寫檔」，已補 `test_refused_writes_never_reach_disk`（三案、寫入值與已存值不同、斷言寫檔函式零呼叫）與正例 `test_allowed_writes_do_reach_disk`。
- 跨程序單一寫者不變：另一程序拿不到鎖 ⇒ 資料根組失敗 ⇒ `settings_available=False`。
- 既有兩支測試（`test_patch_write_failure_keeps_old_value`、`test_write_failure_503_keeps_value` 的 `storage_unavailable` 案）原以 `storage_available=False` 模擬另一程序持鎖，改設 `settings_available=False`；同情境由 `test_lock_held_disables_everything` 以 monkeypatch `LifecycleLock.acquire` 拋例外驗證；真實 flock 爭用（本程序先持鎖再起 app）由實作輪紅隊在暫存目錄實跑，結果 `('BLOCK','FALLBACK')`、三個寫入 503、設定檔不變，未入庫為測試。
- 證偽：`test_vault_group_failure_keeps_saved_settings` 斷言遷移未完成時三個寫入皆 200；`test_settings_folder_failure_keeps_vault_and_conversations` 與 `test_lock_held_disables_everything` 斷言三個寫入皆 503。

## D3：守衛改掃匯點
- `test_architecture.py`「def classify_action_violations(root):」：`classify` 第三參數（或 `action=`）、`prepare_context` 第四參數只能是 `X.risk_action.current()`（無引數）；`**kwargs`、`*args`、改名匯入、把函式當值引用皆判紅。
- 取值點接收者限 `state` 或 `*.state`；以字串取匯點（`getattr`、`vars()[...]`）判紅；轉交者須是模組頂層的匯點函式本身，函式內不得重綁該參數（含 `+=`、海象、`for`、`with … as`、`global`）。以上為實作輪雙通道共同的次要發現，已落。
- 有意例外（綁檔名與形狀）：`instructions.py` 寫死 `"BLOCK"`（指示判定只取等級、不用路由）；`conversation_context.py` 的 `prepare_context` 把自己的 `action` 參數原樣轉交。
- 舊守衛 `risk_action_reads` 保留（多一道，不衝突）。
- 證偽：`test_classify_action_guard_mutations` 17 種繞法各自判紅；`test_classify_action_passthrough_cannot_rebind` 5 種改寫各自判紅；`test_classify_action_guard_allows_known_shapes` 例外換檔或換值即紅。

## 零出境負例
- `test_vault_group_failure_still_zero_egress`：遷移未完成、備份目錄不可用兩案，安全內容與判定器故障皆零出境。
- `test_settings_folder_failure_conversation_zero_egress`：設定目錄不可用＋判定器故障，會話路徑零出境。
- 既有 `test_egress_failclosed.py` 未改。

## 有意不改
- `history_purge` 測試的 `storage_available=False`：該測試驗會話清除不受儲存旗標影響，與設定無關。

## 變異實錄（`tests/test_storage_isolation.py`、`test_risk_action_setting.py`、`test_device_fit_setting.py`、`test_architecture.py` 合跑，基準 125 passed）
- D2 回退（寫入端點改回 `storage_available`）：4 failed。
- D1 回退半邊（設定組失敗時連帶 `storage_available=False`、`vault=None`）：2 failed。
- D1 回退另半邊（金鑰會話組失敗時連帶 `settings_folder=None`）：2 failed。
- D3 守衛放寬（任何寫死值都放行）：5 failed。
- D2 旗標恆真：125 passed（不紅）；旗標恆真＋拿掉 `update()` 的 `folder is None`：前三檔 81 passed（不紅）。原因見 D2：旗標與 folder 判斷等價，拒絕面由例外轉換守住。
- 實作輪補測後：旗標恆真＋拿掉 `folder is None`＋寫檔路徑遇 None 回退到目前目錄：`test_storage_isolation.py` 5 failed（含 `test_refused_writes_never_reach_disk` 三案）。

## 實作輪評審（2026-12-13，雙通道，第 1 輪＝提案＋實作合併）
- 架構：CLEARED（0B/0M/3m）。m1 守衛繞法、m2 旗標冗餘、m3 舊稿殘句與 provider-controls design 未登記——三條皆已落（D2、D3 改稿；settings-risk-action design 三句改寫；provider-controls design 表格改寫；`docs/secure-storage-operations.md` 補句）。
- 紅隊：CLEARED（0B/0M/3m）。m1 守衛繞法（同上）、m2 拒絕面無測試釘住且「檔案未變」斷言寫入同值、m3 `test_no_lifespan_is_block` 沒有寫入請求——皆以 `test_refused_writes_never_reach_disk`（含未跑 lifespan 案）落。
- 告知負責人：金鑰會話組失敗時，雲端目標的錯誤碼由 `PROVIDER_CONTROLS_UNAVAILABLE` 變為 `VAULT_UNAVAILABLE`（兩者皆在契約 503 描述內，零出境不變）；web 依錯誤碼顯示文案，使用者看到的提示改為金鑰庫不可用，較貼近實情。
