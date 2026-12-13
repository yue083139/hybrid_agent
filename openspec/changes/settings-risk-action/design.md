# Design：高危預設處置改為設定頁可寫 v0.2

## Context

動機見 proposal.md「Why」。行號錨以 `2b80504`（`origin/dev`）為準：

- 設定來源只有環境變數：`services/gateway/src/hybrid_gateway/config.py:10`「env_prefix="HYBRID_", env_file=".env"」、`:15`「high_risk_action: str = "LOCAL"」、`:37`「@field_validator("high_risk_action")」只收 `LOCAL`／`BLOCK`。
- 取值點有三處，皆讀同一個 `Settings` 物件：`app.py:159`「decision = await classify(body.text, ollama, settings.high_risk_action」（`/v1/classify`）、`app.py:165`「body.message, ollama, settings.high_risk_action」（`/v1/chat`）、`api/conversations.py:124`「request.app.state.settings.high_risk_action,」（會話）。唯讀端點 `app.py:150`「@app.get("/v1/settings")」。
- 設定值即高危路由：`risk.py:75`「route = action if level == "HIGH_RISK"」；判定器故障也用它：`risk.py:68`「reason_code="CLASSIFIER_UNAVAILABLE", route=action」。`egress.py:73`「if result.level != "HIGH_RISK" or result.route != "BLOCK":」決定是否本地回答；override-three-choices D4 將改為 `target=ollama` 一律本地回答。
- 來源守衛：`api_guard.py` `origin_allowed` 要求迴路來源、Host 白名單與 Origin 白名單，套用於全部 `/v1/*`（`app.py:107`「app.add_middleware(OriginGuard, settings=settings)」）。媒體型別守衛只管 `PUT /v1/keys/*`（`api/keys.py:38`「scope["method"] == "PUT" and scope["path"].startswith("/v1/keys/")」）。
- 資料根：`storage_paths.py:41`「class DataPaths:」只有 `root`／`vault`／`backups`；lifespan 對三者 `secure_directory`（限 OS 使用者與系統管理者）。`LifecycleLock` 拿鎖失敗時拋 `VaultUnavailable`（`storage_lock.py:37`「raise VaultUnavailable() from None」），lifespan 只把 `storage_available` 設為 False 後**繼續服務**（`app.py:71`「except VaultUnavailable:」），所以第二個 gateway 程序仍會起來，只是不可寫資料。
- 前端：`apps/web/src/SettingsPage.tsx:118`「由 gateway 管理，這裡僅供查看。」；`apps/web/src/api.ts:125` `parseSettings` 只取兩欄、忽略多餘鍵（舊前端遇新欄位不壞）。
- 契約：`contracts/openapi.yaml:183`「summary: 目前設定（唯讀；寫入另立卡）」；`Settings` 為 `additionalProperties: false`、`required: [high_risk_action, classifier_model]`（`:995`「    Settings:」起）。
- 測試隔離：`services/gateway/tests/conftest.py` 已把 `HYBRID_DATA_DIR` 指到 `tmp_path`，新設定檔不會碰到真實資料根；但不清 `HYBRID_HIGH_RISK_ACTION`，實作輪須補 `monkeypatch.delenv`，否則開發機環境變數會讓測試落到「鎖定」分支。

### 探針實錄（提案前，記錄現況）

指令：`cd services/gateway && uv run pytest -q -s tests/test_settings_risk_action_probe.py`。依賴版本（`uv run python -c "import importlib.metadata as m; ..."` 原樣）：`{'pydantic-settings': '2.15.0', 'pydantic': '2.13.5', 'fastapi': '0.142.2', 'starlette': '1.7.0'}`。原樣輸出（亦存 `probes/results/2026-12-09-settings-risk-action-probe.txt`）：

```
[探針] (a) 環境變數 BLOCK 時 GET /v1/settings: {'high_risk_action': 'BLOCK', 'classifier_model': 'qwen3:4b'}
[探針] (b) PUT /v1/settings: status=405 之後=LOCAL
[探針] (b) PATCH /v1/settings: status=405 之後=LOCAL
[探針] (b) POST /v1/settings: status=405 之後=LOCAL
[探針] (c) 外來 Host: GET=403 {'code': 'ORIGIN_REJECTED'} PATCH=403
[探針] (c) 外來 Origin: GET=403 {'code': 'ORIGIN_REJECTED'} PATCH=403
[探針] (c) 非迴路來源: GET=403 {'code': 'ORIGIN_REJECTED'} PATCH=403
[探針] (d) 環境變數='ALLOW': ValidationError 錯誤數=1
[探針] (d) 環境變數='block': ValidationError 錯誤數=1
[探針] (d) 環境變數='': ValidationError 錯誤數=1
[探針] (e) model_fields_set 含 high_risk_action: {'預設': False, '環境變數（值同預設）': True, '.env 檔': True, '建構參數': True}
[探針] (f) 指派 ALLOW 後屬性值: ALLOW
[探針] (g) 執行期改 settings.high_risk_action=LOCAL: status=200 route=LOCAL reason=CREDENTIAL 雲端呼叫=0
[探針] (g) 執行期改 settings.high_risk_action=BLOCK: status=200 route=BLOCK reason=CREDENTIAL 雲端呼叫=0
[探針] (g) 執行期改 settings.high_risk_action=ALLOW: status=500 route=None reason=None 雲端呼叫=0
[探針] (h) FastAPI JSON 本體依 Content-Type: {'application/json': 200, 'text/plain': 422, '（無）': 422}
16 passed in 11.52s
```

讀法：(b) 目前沒有任何寫入路徑。(c) 來源守衛已涵蓋 `/v1/settings` 的讀與寫，本卡不必新增守衛。(d) 環境變數不合法時 `Settings()` 拋例外、gateway 起不來，屬既有的「不起即不出境」，本卡不改。(e) 倉外行為：pydantic-settings 2.15.0 把環境變數、`.env` 檔與建構參數都算入 `model_fields_set`，值等於預設也算，預設則不算——決策 D2 用它判斷「環境變數有設」。(f)(g) `Settings` 沒開 `validate_assignment`，指派列舉外的值不被擋，`ClassifyResponse` 建構時才拋、回 500（雲端仍 0 次）；所以 D3 不能靠「改 `Settings` 屬性」做執行期設定。(h) 倉外行為：FastAPI 0.142.2 對 `text/plain` 與缺 `Content-Type` 的 JSON 本體回 422，跨站簡單請求打不進模型；D6 仍加 415 守衛，不依賴框架版本。

### 對標（知識時點 2026-12-09）

- **Open WebUI**（[O3'] https://docs.openwebui.com/reference/env-configuration ，2026-12-09 存取）：`PersistentConfig` 的變數「On first launch, all environment variables are treated equally」，之後「will use the internally stored values」；預設「Values saved in the database (via the Admin UI) take precedence」；`ENABLE_PERSISTENT_CONFIG=False` 時「you may still be able to edit settings in the Admin UI. However, these changes are NOT saved」。即：資料庫優先、環境變數首啟後靜默失效，關閉持久化時介面改了也不存。
- **LibreChat**（設定頁對標研究 [L2]）：介面與保留政策寫在 `librechat.yaml`，只能改檔重啟，無執行期寫入。
- **Gemini 公司與學校帳號**（同研究 [M1]）：管理員政策鎖定時使用者不能自管活動紀錄設定——「上層來源鎖定、介面唯讀並說明」。
- 裁剪：取 Open WebUI「介面可寫、持久化到資料根」，**不取**其「資料庫優先」與「改了卻不存」兩種靜默行為，改取 Gemini 式「上層來源鎖定並明示」（D2）。Microsoft Presidio、LLM Guard、NeMo Guardrails 的處置設定皆為部署期組態檔，無執行期寫入可對標（據公開文件，知識時點 2026-06，未另探針）。

## Goals / Non-Goals

Goals：設定頁可改高危處置；重啟後保留；環境變數與執行期設定的優先序明確；讀檔失敗或值不合法時落 `BLOCK`；改值留稽核；只收本機同源寫入。

Non-Goals：分類模型仍唯讀（屬風險分級口徑，另卡）；不改 `LOCAL`／`BLOCK` 以外的處置（不新增「放行」）；不改環境變數不合法時啟動失敗的既有行為；不做多使用者權限；外部手改設定檔不即時生效（重啟才讀）。

## Decisions

### D1 持久化位置與格式

- 路徑 `<data_dir>/settings/high-risk-action.json`；`DataPaths` 加 `settings` 目錄，lifespan 與其他資料目錄一起 `secure_directory`。
- 內容固定 `{"version": 1, "value": "LOCAL"|"BLOCK"}`，UTF-8，無其他鍵。
- 寫入：同目錄暫存檔 → `flush`＋`os.fsync` → `os.replace` → 成功後才更新記憶體值並回 200。任一步拋例外 ⇒ 刪暫存檔、記憶體值不變、回 503 `SETTINGS_UNAVAILABLE`。程序內以 `threading.Lock` 串行化寫入。跨程序：`LifecycleLock` 不會讓第二個程序退出，但會使其 `storage_available=False`；PATCH 在 `storage_available` 為假時一律回 503 `SETTINGS_UNAVAILABLE`、不寫檔（D6），因此同一時間只有持鎖程序能寫。（storage-isolation 卡已改：設定寫入改看 `settings_available`，金鑰會話組失敗不再使設定落 `BLOCK`；見該卡 D1、D2）第二個程序讀檔則依 D3：資料根不可用 ⇒ `BLOCK`／`FALLBACK`。
- `storage_available` 不只表示資料根：`app.py:64`～`:65`「if paths.vault.with_name(paths.vault.name + ".migration-incomplete").exists():」金鑰庫遷移未完成時也會使其為假，高危處置因此連帶落 `BLOCK`／`FALLBACK`、PATCH 回 503。方向保守，接受；實作輪若改用「資料根可用」專屬旗標判斷，於 PR 另行記錄（tasks 5.3）。（storage-isolation 卡已改：設定寫入改看 `settings_available`，金鑰會話組失敗不再使設定落 `BLOCK`；見該卡 D1、D2）
- 一個設定一個檔：其他設定卡若也要執行期設定，各用自己的檔，一個檔損毀不會連帶把這個值打成 `BLOCK`，也不會讓別的設定失效。
- 不進 vault.db：值不是機密；進 SQLite 要加表（資料庫 migration，另一層 S 審查）且讓「金鑰庫不可用」連帶「設定讀不到」。代價：完整性只靠目錄 ACL，與 `.env` 同級。

**證偽欄**：可證偽。`test_patch_persists_across_restart`：PATCH `BLOCK` 回 200 後以同一 `data_dir` 重建 app，GET 回 `BLOCK`／`RUNTIME`。`test_patch_write_failure_keeps_old_value`（參數化）：①monkeypatch `os.replace` 拋 `OSError`；②`app.state.storage_available=False`（模擬第二個程序拿不到 `LifecycleLock`）。兩案皆斷言 503 `SETTINGS_UNAVAILABLE`、檔內容與 GET 皆為舊值、無殘留暫存檔。

### D2 優先序：環境變數鎖定＞設定檔＞預設

| 條件 | 生效值 | `high_risk_action_source` | PATCH |
|---|---|---|---|
| `"high_risk_action" in settings.model_fields_set`（環境變數、`.env`、建構參數） | 環境值 | `ENV` | 409 `SETTING_LOCKED`，不寫檔 |
| 否則設定檔存在且合法 | 檔內值 | `RUNTIME` | 可寫 |
| 否則設定檔存在但不合法或讀不出 | `BLOCK` | `FALLBACK` | 可寫（寫入即修復） |
| 否則資料根不可用、`settings` 目錄未過 `secure_directory`、通過權限檢查後讀檔時目錄已不在（競態防線）、lifespan 未讀檔 | `BLOCK` | `FALLBACK` | 依 D6（資料根不可用時 503） |
| 否則（資料根可用、目錄存在且通過 `secure_directory`，檔不存在） | `LOCAL` | `DEFAULT` | 可寫 |

- 判斷「環境變數有設」用 `model_fields_set`（探針 (e) 已實錄倉外行為；值等於預設也算有設）。
- 不採 Open WebUI 的「資料庫優先」：`.env` 寫了 `BLOCK` 卻被頁面上的舊值蓋掉，而且沒有任何提示，是靜默失效。也不採「兩者取較保守」：使用者在頁面改成 `LOCAL` 會看似成功卻不生效。
- 屬取捨，理由：鎖定讓「誰說了算」只有一個答案、介面可明示；代價是已在 `.env` 設此鍵的人要刪掉才能用頁面（proposal 未決 1）。

**證偽欄**：可證偽。`test_env_locks_setting`：環境變數 `BLOCK`、預先寫入 `LOCAL` 檔，斷言 GET 為 `BLOCK`／`ENV`、PATCH `LOCAL` 回 409 `SETTING_LOCKED`、檔內容不變、高危雲端目標請求 `route=BLOCK`。`test_source_default_and_runtime`：無環境變數、無檔 ⇒ `LOCAL`／`DEFAULT`；PATCH 後 ⇒ `RUNTIME`。

### D3 fail-closed：讀不出或不合法一律 `BLOCK`

- `DEFAULT` 的唯一條件：`storage_available` 為真、`settings` 目錄存在且本次 lifespan 對它 `secure_directory` 成功，且 `open` 拋 `FileNotFoundError`。父目錄不在時 `open` 拋的也是 `FileNotFoundError`，不能單憑例外型別判斷「沒存過」（提案輪紅隊 M1）。資料根不可用（`storage_paths` 或 `secure_directory` 拋 `VaultUnavailable`、`storage_available` 為假）一律 `BLOCK`／`FALLBACK`（storage-isolation 卡已改：設定寫入改看 `settings_available`，金鑰會話組失敗不再使設定落 `BLOCK`；見該卡 D1、D2），`/v1/chat` 與會話照常回 200（`route=BLOCK`），不得 500。
- 「不合法」＝下列任一：`open`／`read` 拋 `FileNotFoundError` 以外的 `OSError`；非 UTF-8；JSON 解析失敗；頂層非物件；鍵集合不等於 `{"version","value"}`；`version` 不是整數 `1`；`value` 不是字串 `LOCAL` 或 `BLOCK`（大小寫敏感，`block` 不合法）；檔大於 1 KiB（不讀全文）。
- 讀取時機：**lifespan 內**（`secure_directory` 之後、`yield` 之前）讀檔進快取，不做惰性讀檔——避免首次讀檔與 PATCH 競態時舊值蓋回新值（提案輪兩通道 m1）。之後只讀記憶體；PATCH 成功後在寫入鎖內更新快取；重啟重讀。不每請求讀檔。
- 快取初值為 `BLOCK`／`FALLBACK`：lifespan 沒跑到（如未以 `with` 使用的 `TestClient`）或讀檔拋例外時，取值點回 `BLOCK`／`FALLBACK`，不回 `DEFAULT`。`ENV` 來源不需讀檔，建構時即定。
- 取值點回傳前再驗一次 `value ∈ {LOCAL, BLOCK}`，否則回 `BLOCK`——擋住探針 (f)(g) 的「指派繞過驗證 ⇒ 500」。`Settings.high_risk_action` 不再於執行期被指派（架構測試守，D4）。
- `FALLBACK` 時記一行 WARNING（D5），GET 照實回 `FALLBACK`，設定頁顯示警示。
- 判定器故障仍 `route=action`（`risk.py:68`）：兩個值都不出境，fail-closed 不受本卡影響；本卡對每條判定路徑 × 兩值各補一條雲端 0 次負例。

**證偽欄**：可證偽。`test_corrupt_file_falls_back_to_block`（參數化：非 JSON、非 UTF-8、`{"version":1,"value":"ALLOW"}`、`"block"`、多一鍵、`version` 為 2、陣列、1 KiB＋1、讀取 `PermissionError`、**已存 `BLOCK` 後資料根不可用（`secure_directory` monkeypatch 拋 `VaultUnavailable`，或 monkeypatch `secure_directory` 不建目錄，使通過檢查後目錄仍不在——**競態防線**，不是「刪目錄」的驗收）**），外加同一組參數的正例「合法 `{"version":1,"value":"LOCAL"}` 檔 ⇒ `LOCAL`／`RUNTIME`」（證明 lifespan 確實讀了檔，避免全案因 lifespan 未跑而假綠成 `BLOCK`）；全部案例 MUST 以 `with TestClient(...)` 執行：每案 GET 為 `BLOCK`／`FALLBACK`，`/v1/chat` 與會話的高危雲端目標請求 `route=BLOCK`、雲端 0 次。`test_no_lifespan_is_block`：未以 `with` 使用的 `TestClient`（lifespan 未跑）、無環境變數，高危雲端目標請求 `route=BLOCK`、雲端 0 次、GET 來源 `FALLBACK`。`test_invalid_runtime_value_is_block`：把快取值改成 `ALLOW`，斷言回 200、`route=BLOCK`（現況探針 (g) 的 500 屆時轉為 200，即證修正生效）。`test_classifier_fault_zero_egress_under_both_actions`：`/v1/chat`、會話 × `LOCAL`／`BLOCK` × 判定器逾時 ⇒ 雲端 0 次。

### D4 語意與單一取值點，對齊 override-three-choices D4

- 設定的語意定為「**高危且目標為雲端模型時**的自動處置」：`LOCAL`＝改由本機模型回答，`BLOCK`＝拒絕（使用者可再依 override-three-choices 三選一）。`target.provider=ollama` 一律本地回答，不受此設定影響（override-three-choices D4）。判定器故障同樣依此設定路由（不出境）。
- 取值點：新增 `hybrid_gateway/runtime_settings.py` 的 `RiskActionSetting`，掛在 `app.state.risk_action`；`/v1/classify`、`/v1/chat`、會話 `prepare_context` 三處一律 `app.state.risk_action.current()`。每請求只在進入判定前取一次值傳下去，請求中途改值不影響本請求。
- 架構測試 `test_risk_action_single_source`：掃 `services/gateway/src/`，`.high_risk_action` 屬性讀取只准出現在 `config.py` 與 `runtime_settings.py`；負例：在暫存複本的 `app.py` 加回 `settings.high_risk_action` 讀取，測試須紅（變異實錄貼 PR）。
- 實作順序：本卡實作排在 override-three-choices 合入 `dev` 之後（契約亦基於其 0.5.0）。

**證偽欄**：可證偽。`test_patch_takes_effect_next_request`：PATCH `BLOCK` 後下一則高危雲端目標請求（`/v1/chat` 與會話各一）`route=BLOCK`，再 PATCH `LOCAL` 後 `route=LOCAL`、`answer` 非 null，四次雲端皆 0。`test_ollama_target_ignores_block_setting`（D4 合入後）：`BLOCK` 下 `target=ollama` 高危 `route=LOCAL`。架構測試如上。

### D5 稽核日誌

- logger `hybrid_gateway.settings`：
  - 成功：INFO `setting=high_risk_action old=%s new=%s source=RUNTIME`（`old` 為改前生效值，可為 `FALLBACK` 下的 `BLOCK`）。
  - 被鎖：INFO `setting=high_risk_action rejected=SETTING_LOCKED`。
  - 寫入失敗：WARNING `setting=high_risk_action write=failed`。
  - 讀檔落保守值：WARNING `setting=high_risk_action fallback=BLOCK reason=%s`，`reason ∈ {UNREADABLE, INVALID}`。
- 參數只來自固定列舉；不記請求本體、檔案內容、檔案路徑、例外訊息（`OSError` 訊息含使用者目錄路徑）、來源位址。
- 不另建稽核檔：沿用既有日誌出口，與覆寫稽核（`app.py:180`「"id=%s override=true original_reason=%s categories=%s route=%s",」）同一層級。

**證偽欄**：可證偽。`test_settings_audit_log_fields`：caplog 擷取 PATCH 成功、被鎖、寫入失敗、損毀回退四案，斷言每行符合 `^setting=high_risk_action( [a-z_]+=([A-Z_]+|failed))+$`（實作輪對齊：原正則只收大寫值，與本節列出的字面值 `write=failed` 互斥，改為額外容許固定字 `failed`；仍不容許路徑、空白或括號），且不含 `data_dir` 字串、`{`、`Errno`。

### D6 寫入端點與本機限制

- `PATCH /v1/settings`，本體 `SettingsUpdate {high_risk_action: LOCAL|BLOCK}`，必填、`extra=forbid`；回 200 與完整 `Settings`。錯誤：403 `ORIGIN_REJECTED`（既有守衛）、409 `SETTING_LOCKED`、415 `UNSUPPORTED_MEDIA_TYPE`、422、503 `SETTINGS_UNAVAILABLE`（含 lifespan 判定資料根不可用時）。
- 同值寫入照寫檔、回 200（把 `DEFAULT`／`FALLBACK` 固化為 `RUNTIME`），稽核照記。
- 本機限制沿用 `OriginGuard`（探針 (c) 已證涵蓋 PATCH）；`KeyMediaGuard` 擴及 `PATCH /v1/settings`：只有一個 `Content-Type` 標頭、且去掉參數後的媒體型別為 `application/json`（容許 `; charset=utf-8` 等參數，同 `api/keys.py:40`「v.split(b";", 1)[0].strip().lower()」既有判斷），否則 415（不依賴探針 (h) 的框架行為）。不加 CORS；不加權杖。
- 屬取捨（不加權杖），理由：單人本機產品；能以迴路＋白名單 Host＋同源 Origin 打進來的程式，已能讀寫規則與金鑰，加權杖不提高門檻；兩個值都不出境，被改的最壞結果是「本地回答」與「拒絕」互換。

**證偽欄**：可證偽。`test_patch_rejects_foreign_and_non_json`（外來 Host、外來 Origin、非迴路、`text/plain`、缺 `Content-Type`、兩個 `Content-Type`）：皆非 2xx，事後檔不存在、GET 仍為 `DEFAULT`。`test_patch_body_validation`：`{}`、`{"high_risk_action":"ALLOW"}`、多一鍵 ⇒ 422，`loc` 不回顯未知鍵名（沿用 `validation_no_echo`）。

### D7 設定頁

- 「目前設定」區塊改名「風險處置」：單選「高危內容選雲端模型時」——「改由本機模型回答」／「拒絕，不回答」，按「儲存」才送 PATCH；送出中停用；以回應為準，不樂觀更新；失敗顯示錯誤並保留伺服器值。
- `ENV`：選項停用，說明「由環境變數 HYBRID_HIGH_RISK_ACTION 鎖定；要在這裡修改，請移除該環境變數後重啟」。`FALLBACK`：`role="alert"`。成因有二——資料根不可用或另一程序持鎖（PATCH 會回 503），與其餘設定檔損毀（重存即修復）——但契約只有 `FALLBACK` 一值，前端不得自行推斷成因，故 GET 階段顯示合併文案「設定無法讀取，暫以『拒絕』處理；請重新儲存，若儲存失敗請檢查資料目錄後重啟」；使用者按儲存而 PATCH 回 503 `SETTINGS_UNAVAILABLE` 時，依該回應改顯示「資料目錄無法存取，請檢查後重啟」，成功則警示消失。細分成因登記為 followup（tasks 5.2），本卡不加欄位。
- 說明一行：「選本機模型（Ollama）時一律本機回答，不受此設定影響。兩種處置都不會把內容送出本機。」
- 分類模型仍唯讀顯示。

**證偽欄**：可證偽。`SettingsPage.test.tsx`：四種 source 的呈現與停用狀態；儲存送出 `PATCH` 本體只含 `high_risk_action`；409／503 回應時畫面值不變並顯示錯誤；`api.test.ts` `parseSettings` 對缺 `high_risk_action_source` 或列舉外值拋錯。

## v0.2 返修對照（提案輪雙通道）

| 藥方 | 落點 |
|---|---|
| M1 資料根不在時「讀不出」被當「檔不存在」 | D2 表新增 FALLBACK 列；D3 首條 `DEFAULT` 唯一條件；D3 證偽欄加資料根不可用案；spec「設定讀取失敗或值不合法時必須以拒絕生效」 |
| M2 409／503 錯誤碼不在 `ErrorBody.code` 列舉 | `contract-delta.md` 差異第 5 項、「不改」段刪 ErrorBody、驗證段補正例 |
| m1 惰性讀檔與寫入競態 | D3 讀取時機改 lifespan、快取初值 `BLOCK`／`FALLBACK`；證偽欄 `test_no_lifespan_is_block` |
| m2 媒體型別口徑與既有守衛不一致 | D6 第三條；spec 第三條需求首句 |
| m3 跨程序鎖前提只對一半 | Context 資料根條；D1 寫入條；D1 證偽欄 `storage_available=False` 案 |
| followup：provider-controls 設定檔布局 | tasks 5.1（協調者已指示對方卡對齊 `settings/`，本卡不改） |

## Risks / Trade-offs

- [環境變數鎖定讓既有 `.env` 使用者無法用頁面改] → 介面明示原因與做法；proposal 未決 1 請負責人自查 `.env`。
- [外部手改設定檔要重啟才生效] → 屬 Non-Goal；手改成不合法值也只會在重啟後落 `BLOCK`。
- [與 override-three-choices、其他設定卡同改 `Settings` 契約] → `contract-delta.md` 標明基於 0.5.0 之後、依合入順序套用並各自升次版號。
- [lifespan 未跑即 `BLOCK`：既有測試若用預設 `Settings` 且未以 `with` 使用 `TestClient`、又期待 `LOCAL`，會轉紅] → tasks 2.7 逐條列出改寫。
- [設定檔非加密] → 值非機密；完整性與 `.env` 同級，由資料根目錄 ACL 保護。

## Migration Plan

注意：`secure_directory` 每次啟動都會重建 `settings` 目錄，所以整個刪掉設定目錄或其父目錄在真實環境等同刪檔，重啟後回到 `DEFAULT`（實作輪紅隊探針：PATCH `BLOCK` → 刪除 `settings` 目錄 → 重啟 → `LOCAL`／`DEFAULT`，雲端 0 次）；這是下方認可的回滾方式，不是 fail-closed 缺口。


無資料遷移：首次啟動無檔即 `DEFAULT`＝`LOCAL`，與現行預設相同；已用環境變數者行為不變（鎖定）。回滾：刪 `settings/high-risk-action.json` 即回到環境變數／預設。

## Open Questions

見 proposal「未決呈裁」兩項，皆不阻塞並已照「我傾向」寫入本稿。
