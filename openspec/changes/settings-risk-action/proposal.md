# 高危預設處置改為設定頁可寫 v0.2

版本：v0.2（提案輪雙通道評審返修：M1、M2、m1～m3）
檔位：S（高危處置屬出境路徑的路由口徑、`contracts/` 變更）；主人：@yue083139；狀態：提案定稿（提案輪回驗兩通道 CLEARED）；實作待 override-three-choices 實作完成後接續；契約差異（`contract-delta.md`）照負責人 2026-12-09「一次全部做完 全部批准」列入批准範圍，定稿版原話入契約抬頭。
評審閉環否：提案輪紅隊 NOT CLEARED（0B/1M/1m）、架構 NOT CLEARED（0B/1M/2m），v0.2 已逐條落藥方（design「v0.2 返修對照」）；v0.2 回驗紅隊、架構兩通道皆 CLEARED，提案定稿（2026-12-09）；回驗附帶三條次要已寫入 design D1、D3、D7 與 M-132，不再回驗。測試與門禁綠否：提案前探針 `services/gateway/tests/test_settings_risk_action_probe.py` 16 passed（記錄現況，不是驗收）；`make gate-pr` 綠（探針提交）、`make gate-docs` 綠（本批）。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-130～M-138，皆 uncovered，守門皆「計畫新增」；不改既有行。

1. 選「新增 `PATCH /v1/settings`，值存 `<data_dir>/settings/high-risk-action.json`（原子置換），不進 vault.db」／代價：多一個非加密小檔、契約加端點與一個必填回應欄位／可被「寫入回 200 後重啟 gateway，GET 不等於寫入值」或「置換中途拋例外後舊檔或記憶體值被改」證偽。
2. 選「優先序＝環境變數（含 `.env`、建構參數）＞設定檔＞預設 `LOCAL`；環境變數有設即鎖定，PATCH 回 409、介面停用並明示」，不採 Open WebUI 的「資料庫優先、環境變數首啟後被忽略」／代價：負責人 `.env` 若已設 `HYBRID_HIGH_RISK_ACTION`，設定頁會鎖住，要刪該行才能在頁面改／可被「環境變數 BLOCK＋檔 LOCAL 時 GET 回 LOCAL 或 PATCH 改動了檔」證偽。
3. 選「只有資料根可用、`settings` 目錄存在且通過 `secure_directory` 時『檔不存在』才算預設 `LOCAL`；設定檔讀不出、格式或值不合法、資料根不可用、lifespan 未讀檔，一律以 `BLOCK` 生效並標 `FALLBACK`；lifespan 讀檔進快取、不惰性讀；執行期取值再驗一次，列舉外值也落 `BLOCK`」／代價：檔損毀或資料根故障時連本地回答都停，須修復或在設定頁重存才恢復／可被「損毀檔或資料根不可用下高危請求 `route` 不為 `BLOCK`」或「列舉外值回 500」證偽。
4. 選「設定語意＝高危且目標為雲端時的自動處置；`target=ollama` 一律本地回答，與 override-three-choices D4 一致；三條判定路徑只經單一取值點」／代價：實作須排在 override-three-choices 之後、加一條架構測試／可被「BLOCK 設定下 `target=ollama` 高危 `route` 不為 `LOCAL`（D4 合入後）」或「`src/` 出現取值點以外的 `.high_risk_action` 讀取」證偽。
5. 選「改值寫稽核日誌一行，只含設定名、舊值、新值、來源；寫入只收本機同源 JSON（沿用 OriginGuard，加 415 守衛）」／代價：無額外驗證權杖，任何能以同源身分打本機的程式都能改（同其現已能改規則與金鑰）／可被「日誌含請求本體、檔案路徑或例外訊息」或「外來 Host／Origin／非迴路／非 JSON 的 PATCH 改動了值」證偽。

## 負責人 2026-12-09 原話（批准範圍）

- 「增加設定頁面可設定的各項常用功能 可另立卡 參考openai claude gemini的介面…或參考開源harness」
- 勾選本卡項目（高危預設處置改為可寫）；「一次全部做完 全部批准」。
- 批准範圍＝本卡提案定稿版的契約差異（`contract-delta.md`）與下方未決照「我傾向」定案。

## 未決呈裁

1. 環境變數鎖定（決策 2）：我傾向環境變數有設即鎖定（對 `.env` 的既有設定不靜默失效）。不阻塞；若改判「設定檔優先」只改取值點一處與介面停用條件。**請負責人自查本機 `.env` 是否有 `HYBRID_HIGH_RISK_ACTION`**（agent 無權讀 `.env`），有則合入後須刪該行才能在頁面改。
2. 設定檔損毀時的提示位置：我傾向只在設定頁顯示（對話頁不加橫幅）。不阻塞。

## Why

高危預設處置現在只能由環境變數設定：`services/gateway/src/hybrid_gateway/config.py:15`「high_risk_action: str = "LOCAL"」，`/v1/settings` 只有 GET（`contracts/openapi.yaml:183`「summary: 目前設定（唯讀；寫入另立卡）」），設定頁只顯示（`apps/web/src/SettingsPage.tsx:118`「由 gateway 管理，這裡僅供查看。」）。改一次要停服務、改 `.env`、重啟。設定頁對標研究（`docs/reviews/settings-page-benchmark.md`，commit 8daded7）第 2 節把本項列為 S 檔「後端＋契約」，負責人 2026-12-09 勾選立卡。

探針另揭三件現況（design「探針實錄」）：環境變數值不合法時整個 gateway 起不來（(d)）；`Settings` 指派不經驗證，列舉外的值會讓高危請求回 500（(f)(g)，雲端 0 次）；外來 Host／Origin／非迴路對 `/v1/settings` 已回 403（(c)）。

## What Changes

- gateway：新增 `runtime_settings.py`（取值點、讀檔、原子寫檔、fail-closed 落 `BLOCK`）；`PATCH /v1/settings`；`/v1/chat`、`/v1/classify`、會話 `prepare_context` 改由取值點取值；`KeyMediaGuard` 擴及 `PATCH /v1/settings`（415）；`DataPaths` 加設定目錄。
- 契約：`Settings` 加必填 `high_risk_action_source`；新增 `SettingsUpdate` 與 `PATCH /v1/settings`；`ErrorBody.code` 列舉加 `SETTING_LOCKED`、`SETTINGS_UNAVAILABLE`（見 `contract-delta.md`，基於 override-three-choices 的 0.5.0 之後）。
- web：設定頁「高危處置」改為二選一＋儲存；鎖定時停用並說明；`FALLBACK` 時警示；分類模型仍唯讀。
- 規格：新增能力 `risk-action-setting`；web-console 加一條設定頁可寫的需求。

## Capabilities

### New Capabilities

- risk-action-setting：高危處置的取值優先序、持久化、fail-closed、寫入端點與稽核。

### Modified Capabilities

- web-console：設定頁可修改高危處置（ADDED requirement，不改既有條文）。

## Impact

gateway（config、runtime_settings、app、api/conversations、api/keys 的媒體型別守衛、storage_paths）、web（SettingsPage、api）、`contracts/openapi.yaml`、README 第 50 行說明。不改資料庫 schema、不改 vault、不改判定口徑與遮罩。不需 ADR：不跨元件、不換技術選型，持久化沿用既有資料根與目錄 ACL。

產品現在要不要：需求為負責人 2026-12-09 勾選（證實）；成本＝一個端點、一個小檔、設定頁一個表單，判定與出境路徑每請求只多一次記憶體讀取，不增加雲端呼叫。

## 驗收

M-130～M-138 見 tasks 第 2 節；每條判定路徑（`/v1/chat`、會話）× 兩個設定值各一條「判定器故障 ⇒ 雲端 0 次」負例。
