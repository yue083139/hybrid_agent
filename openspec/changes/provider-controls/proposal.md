# 供應商控制：連網搜尋開關與停用雲端供應商 v0.4

版本：v0.4（提案輪藥方落 v0.2／v0.3；實作輪架構 M1 落本版 `specs/risk-action-setting/spec.md`，見文末 v0.4 修訂表）
檔位：S（出境路徑：決定使用者內容送往哪家、是否再經搜尋工具外送；`contracts/` 變更）；主人：@yue083139；狀態：已實作（07338d6、b172bcd、6886a70、b2e2343），實作輪藥方 M1、m1 已落實，待開方 agent 回驗與負責人終審；契約差異屬負責人 2026-12-09 預先批准範圍。
評審閉環否：提案輪閉環（紅隊 CLEARED＠v0.2、架構 CLEARED＠v0.3）。實作輪：架構 NOT CLEARED（0B/1M/0m）、紅隊 CLEARED（0B/0M/1m）；M1 落 `specs/risk-action-setting/spec.md`＋design「歸檔順序」，m1 落 `services/gateway/tests/test_provider_controls.py`「test_load_os_error_disables_all_cloud」（fd2b1d7）；待開方 agent 回驗。測試與門禁綠否：每段 `make gate-pr && git commit`；合併態全量 `make gate`（b2e2343）gateway 896／ops 219／web 133／openspec 27／secrets 0／agents 0 綠；gate-eval FAIL，失敗五項與 dev 基線 2b80504 三次相同（masked_cloud_rate 0.667，基線 0.733，門檻 0.80，差異案例全為模型把 SENSITIVE 判成 HIGH_RISK，屬保守方向；本卡未改判定口徑）。先紅、變異與真棧實錄：`probes/results/provider-controls-implementation.txt`、`provider-controls-mutation.txt`、`provider-controls-live.txt`。
矩陣落點：`eval/acceptance/matrix.yaml` M-150～M-159 皆 covered，守門欄為實際測試與探針路徑；不改既有行。

1. 選「停用判斷只放在 `egress` 咽喉：`dispatch`、`provider_metadata`、`probe_capabilities` 第一句 `snapshot = require_enabled(controls, provider)`，取一次快照兼檢查，搜尋值只用該快照，皆在取金鑰前，`controls` 為無預設值的必填參數」／代價：三個入口與所有呼叫點、測試替身都要改簽名／可被「任一家停用後，`/v1/chat`、會話、模型清單、連線測試、探針 CLI 任一路徑假轉接器呼叫次數不為 0」或「把 egress 某入口的檢查刪掉後架構測試仍綠」證偽。
2. 選「選到停用的供應商一律 409 `PROVIDER_DISABLED`、零出境，不分風險等級，不自動改送其他雲端或本地；已存會話的 `target` 指向停用者時同樣拒絕，前端停用送出鈕並提示改選」／代價：高危訊息原本可本地降級回答，選了停用者時也被拒；使用者得手動改選／可被「停用 `anthropic` 後會話送出得到 200 或任一轉接器被呼叫」證偽。
3. 選「設定存獨立檔 `<data_dir>/settings/provider-controls.json`；載入成功前一律為不可用態；檔不存在＝出廠值（三家啟用、搜尋開，等同現況）；檔存在卻讀不出、格式不合或路徑不安全＝不可用態：三家一律視為停用、搜尋關，雲端請求 503 `PROVIDER_CONTROLS_UNAVAILABLE`，本地照常」／代價：設定檔損毀時雲端全停，直到使用者在設定頁重存；檔案不加密、無竄改偵測（屬取捨）／可被「損毀檔下任一雲端呼叫次數不為 0」或「檔不存在時行為與現況不同」證偽。
4. 選「連網搜尋為單一全域開關，不做逐會話」；關閉時三家生成請求不帶搜尋工具與 OpenAI 固定附句、`sources` 恆空／代價：無法只在某會話開搜尋；逐會話另立 followup／可被「搜尋關時任一家生成請求含 `tools` 或 OpenAI 附句」證偽。
5. 選「新端點 `GET/PUT /v1/provider-controls`（全量覆寫），不併入 `/v1/settings`」，設定變更與拒絕各記一行固定欄位稽核、不含原文與金鑰／代價：多一組端點；與 settings-risk-action 的 `/v1/settings` 寫入分開，設定頁要打兩支 API／可被「日誌含合成訊息或假金鑰字面量」證偽。

## 負責人 2026-12-09 原話（批准範圍）

- 「增加設定頁面可設定的各項常用功能 可另立卡 參考openai claude gemini的介面…或參考開源harness」
- 勾選本卡項目：provider-controls（連網搜尋開關、停用某家供應商）。
- 「一次全部做完 全部批准」：批准範圍＝本卡提案定稿版的契約差異（`contract-delta.md`）與下列未決照「我傾向」。S 卡合入前負責人終審不省略。

## 未決呈裁

1. 出廠值的搜尋開關（design D4）：維持現況「開」，或改「關」縮小出境面。我傾向維持「開」——cloud-web-search 為負責人 2026-10-05 已批准的現行行為，改預設會讓既有使用者無聲失去來源。不阻塞（改判只動一個常數與一條驗收）。
2. 停用者在對話選單的呈現（design D7）：標「（已停用）」並設為不可選，而非整個隱藏。我傾向不可選＋標示——已存會話仍須顯示它原本用哪家，隱藏會讓選單出現空白值。不阻塞。
3. 本卡契約版號（`contract-delta.md` 差異 1）：依實作套用順序升一個 minor；若緊接 override-three-choices 即 0.5.0→0.6.0。我傾向依序套用時再定實際號。不阻塞。

## Why

現況（探針原樣輸出見 design「探針實錄」）：

- `services/gateway/src/hybrid_gateway/egress.py:95`「web_search=True,」寫死，SAFE／SENSITIVE 出境時三家一律帶官方搜尋工具，使用者無法關閉；搜尋工具會讓供應商再把（遮罩後）內容轉成查詢送往其搜尋後端，多一層出境面。
- 沒有任何停用供應商的機制：`dispatch` 參數只有 `decision, original, target, client, vault`；三家只要有金鑰就能被選、被呼叫；要「不送某家」只能刪金鑰，刪了又要重貼。
- `/v1/provider-controls` 不存在（404），`/v1/settings` 只有 `classifier_model`、`high_risk_action` 兩鍵。

對標（design「業界對標」）：Open WebUI 由管理員在 Connections 管供應商、在 Features 開關網頁搜尋且「管理員全域關閉後使用者不能自行開啟」；LibreChat 以 `ENDPOINTS` 列出可用端點、`interface.webSearch` 開關搜尋工具。本專案單人本機，兩層合成一層：使用者即管理員。

## What Changes

- **控制狀態**：`ProviderControls { web_search: bool, providers: { openai: bool, gemini: bool, anthropic: bool } }`，存 `<data_dir>/settings/provider-controls.json`（與 settings-risk-action 的 `<data_dir>/settings/` 布局一致），暫存檔先過 `secure_file` 再原子替換；初值為不可用態，啟動載入成功才換成檔值或出廠值，PUT 寫入成功才換記憶體值。
- **咽喉檢查**：`egress.dispatch`、`provider_metadata`、`probe_capabilities` 加必填 `controls`；入口先取快照，雲端目標停用 ⇒ `DispatchFailure("PROVIDER_DISABLED", 409)`，不可用態 ⇒ `DispatchFailure("PROVIDER_CONTROLS_UNAVAILABLE", 503)`；皆在 `get_secret` 之前。`web_search` 改取快照值。
- **會話**：拒絕時輪次 `failed`、`error_code` 為上述兩碼；不自動改送；會話 `target` 照 `reserve` 記為本輪所選（`history.py:249`），gateway 不另行回寫。
- **前端**：設定頁新增「雲端供應商」區（每家啟用開關）與「連網搜尋」開關；對話與會話選單中停用者不可選並標「（已停用）」；目前選取或會話 `target` 為停用者時送出鈕停用並提示；歷史訊息的目標已停用時，重送鈕停用並提示；不對停用者打模型清單；讀控制失敗時視三家皆停用並顯示提示。
- **稽核**：PUT 成功記 `provider_controls web_search=on|off disabled=<清單>`；拒絕記 `id=<請求 id> code=<碼> provider=<家>`；均不含原文、規則文字與金鑰。
- **架構測試**：AST 守「egress 內凡呼叫轉接器的函式，第一句即 `snapshot = require_enabled(controls, <provider>)`、不另取快照」與「`controls` 無預設值」，附變異負例；三家 × 各出境路徑「停用 ⇒ 0 次」負例。
- **契約**：見 `contract-delta.md`。

## Capabilities

### New Capabilities

- `provider-controls`：供應商啟停與搜尋開關的保存、讀取保守值、咽喉檢查、會話行為、前端呈現與稽核。

### Modified Capabilities

- `cloud-web-search`：「三家生成請求帶搜尋工具」改為只在搜尋開關為開時帶工具。
- `egress-routing`：「路由必須依最終風險等級與使用者選擇決定」加「雲端目標停用或控制設定不可用時先於路由拒絕」；以 override-three-choices v0.3 的同名 MODIFIED 為底，歸檔須在 override-three-choices 之後。
- `risk-action-setting`：「設定讀取失敗或值不合法時必須以拒絕生效」加「雲端目標且控制設定不可用時依 egress-routing 回 503」例外並改兩情境（實作輪架構 M1）；以 settings-risk-action v0.2 同名需求為底，歸檔須在 settings-risk-action 之後。

## Impact

- gateway：新增 `provider_controls.py`（載入、驗證、原子寫入、快照）與 `api/provider_controls.py`（端點）；改 `egress.py`（三入口）、`app.py`（啟動載入、呼叫點、稽核）、`api/conversations.py`（呼叫點、稽核）、`history_errors.py` 與 `conversation_models.py`（兩個錯誤碼）、`probes/cloud_model_capability_probe.py`（CLI 讀控制檔）；`tests/test_architecture.py` 加 AST 檢查。不新增依賴、不改 SQLite 結構（無 migration）。
- web：`api.ts`（型別與解析）、`SettingsPage.tsx`、`App.tsx`、`Conversations.tsx`、對應測試。
- `contracts/openapi.yaml`：見 `contract-delta.md`，基於 0.5.0（override-three-choices）之後依序套用。
- 既有測試：所有直接呼叫 `egress.dispatch`／`provider_metadata`／`probe_capabilities` 的測試補 `controls` 參數：`git grep -c "dispatch(\|provider_metadata(\|probe_capabilities(" -- services/gateway/tests probes` 於 2b80504 列出測試 13 處（`test_cloud_web_search.py` 2、`test_conversation_egress.py` 2、`test_merge_routing.py` 2、`test_model_capability_probe.py` 4、`test_openai_endpoints.py` 1、`test_semantic_rules.py` 2）與探針 CLI 1 處；`probes/results/` 內 8 處為歷史輸出，有意不改。
- Followup（不阻塞，主人 @yue083139）：逐會話搜尋開關另立卡 `per-conversation-search`；Ollama 本地模型的停用不在本卡（不出境）。

## v0.2 修訂（提案輪評審藥方）

| 藥方 | 落點 |
|---|---|
| M1 載入前初值寫死為不可用態 | design D4；spec provider-controls「控制設定的保存與讀取保守值」；M-154 |
| M2 egress-routing MODIFIED delta | `specs/egress-routing/spec.md`；本檔 Modified Capabilities；design「歸檔順序」 |
| M3 錯誤碼三處列舉 | `contract-delta.md` 差異 4 |
| m1 target 措辭 | 本檔 What Changes「會話」；design D2；spec 與 contract-delta 差異 5 |
| m2 secure_file 先於 os.replace | design D3；M-155 |
| m3 歷史訊息重送鈕 | design D7；spec 介面需求；M-159 |
| m4 設定檔位置 `<data_dir>/settings/` | 本檔、design D3、Migration Plan |
| followup（AST 判據、覆寫稽核、N10 註解、history-data-controls 依賴） | tasks 2.6、2.7；contract-delta 差異 7；design D3 |

## v0.3 修訂（v0.2 回驗藥方）

| 藥方 | 落點 |
|---|---|
| N1 AST 判據與 D1 寫法統一為第一句 `snapshot = require_enabled(controls, provider)`，取一次快照兼檢查 | design D1 選項 A 與 AST 段；tasks 2.1、2.7；本檔決策 1 與 What Changes「架構測試」 |
| N2 egress-routing「高危請求不出境」WHEN 加限定 | `specs/egress-routing/spec.md`「高危請求不出境」情境 |
| 外包檢查：D3 跨卡依賴落點 | design D3「跨卡依賴」段（history-data-controls commit f6a37fb） |

## v0.4 修訂（實作輪藥方）

| 藥方 | 落點 |
|---|---|
| M1 risk-action-setting「照常回應 route=BLOCK」「高危雲端目標 MUST 回 200」與本卡控制不可用即 503 互斥 | `specs/risk-action-setting/spec.md`（MODIFIED，加雲端目標且控制不可用時 503 的例外並改兩情境）；本檔 Modified Capabilities；design「歸檔順序」settings-risk-action 須先歸檔 |
| m1 `load()` 讀檔 OSError 分支無負例 | `services/gateway/tests/test_provider_controls.py`「test_load_os_error_disables_all_cloud」（fd2b1d7）；變異實錄 `probes/results/provider-controls-implementation.txt` 文末 |
