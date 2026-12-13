# Design：供應商控制（連網搜尋開關與停用雲端供應商）v0.3

## Context

動機見 proposal.md「Why」。行號錨以 `2b80504`（`origin/dev`）為準：

- 搜尋寫死開啟：`services/gateway/src/hybrid_gateway/egress.py:95`「web_search=True,」。轉接器本身支援關閉：`providers.py:83`「web_search: bool = False,」、`providers.py:244`「if not web_search:」（不帶工具直接送一次）。
- 咽喉入口三個：`egress.py:24`「async def provider_metadata(provider: str, *, vault=None)」、`egress.py:49`「async def probe_capabilities(provider: str, model: str, *, vault=None)」、`egress.py:67`「async def dispatch(decision: Decision, original: str, target: Target, client: OllamaClient, *, vault=None):」。
- 呼叫點：`app.py:130`、`app.py:138`（模型清單、連線測試）、`app.py:187`「result = await dispatch(decision, body.message, body.target, ollama, vault=app.state.vault)」、`api/conversations.py:151`「return await dispatch(」、`probes/cloud_model_capability_probe.py:18`。
- 架構測試只守匯入：`services/gateway/tests/test_architecture.py:25`「if path != root / "egress.py" and any(」；不守「egress 內呼叫轉接器前做了什麼」。
- 會話預約會無條件把會話 `target` 改成這一輪的 `target`：`history.py:249`「c.target = body.target」。
- `create_app` 先填樂觀初值、`lifespan` 才做實際載入（`app.py:101`「app.state.vault = vault」、`app.py:104`「app.state.storage_available = True」）；不加 `with` 的 `TestClient` 不跑 `lifespan`（紅隊實錄 `bare lifespan ran: False`）。本卡不沿用此先例（D4）。
- 會話錯誤碼對應狀態：`history_errors.py:3`「STATUS = {」，未列者預設 503。
- 讀取保守值先例：`api/rules.py:39`「"""未初始化（庫不存在）視為空名單；庫存在卻不可用或任一列讀不出一律不可用，交由判定鏈 fail-closed。"""」。
- 專用資料目錄與檔案 ACL：`storage_paths.py:130`「def secure_file(path, *, created=False):」，失敗一律 `VaultUnavailable`。

### 探針實錄（提案前，記錄現況）

指令：`cd services/gateway && uv run python ../../probes/provider_controls_probe.py`（假轉接器、假金鑰 `sk-` 後接全 0），另跑既有測試證明轉接器 `web_search=False` 時不帶工具。原樣輸出（已存 `probes/results/provider-controls-probe.txt`）：

```
[探針] (a) call_provider 預設參數： web_search: bool = False
[探針] (b) dispatch SAFE target=openai: 轉接器呼叫=[('call_provider', 'openai', True)]
[探針] (b) dispatch SAFE target=gemini: 轉接器呼叫=[('call_provider', 'gemini', True)]
[探針] (b) dispatch SAFE target=anthropic: 轉接器呼叫=[('call_provider', 'anthropic', True)]
[探針] (c) dispatch 參數： ['decision', 'original', 'target', 'client', 'vault']
[探針] (c) provider_metadata 參數： ['provider', 'vault']
[探針] (d) GET /v1/settings 鍵： ['classifier_model', 'high_risk_action']
[探針] (d) GET /v1/provider-controls 狀態碼： 404
[探針] (e) GET /v1/providers/openai/models 狀態碼=200
[探針] (e) GET /v1/providers/gemini/models 狀態碼=200
[探針] (e) GET /v1/providers/anthropic/models 狀態碼=200
[探針] (e) 模型清單轉接器呼叫： [('list_provider_models', 'openai', None), ('list_provider_models', 'gemini', None), ('list_provider_models', 'anthropic', None)]
services/gateway/src/hybrid_gateway/egress.py:95:                web_search=True,
```

`uv run pytest -q tests/test_cloud_web_search.py -k "without_flag or metadata_listing_never" -p no:cacheprovider`：

```
6 passed, 60 deselected in 18.60s
```

讀法：(a)(b) 轉接器預設關，但 `dispatch` 對三家一律傳 `True`——搜尋現況是「預設開且不可關」。(c) 咽喉入口沒有任何供應商啟停參數。(d) 沒有控制端點。(e) 三家只要有金鑰，模型清單就會打上游——停用必須連 metadata 一起擋。既有測試 `test_without_flag_no_tools_and_no_sources`（三家）證明 `web_search=False` 時生成請求無 `tools`、`include`、`tool_choice`、`instructions`，D4 不需要改轉接器。

### 業界對標

知識時點：2026-12-09 線上核對（下列網址當日存取）；未讀到全文者標「摘」。風險判定類對標（Presidio、LLM Guard、NeMo Guardrails）不適用：本卡不碰判定口徑與遮罩。

- **Open WebUI**（https://docs.openwebui.com/getting-started/quick-start/settings.md ）：供應商連線由管理員在 Admin Settings › Connections 新增並全站共用；網頁搜尋等功能由管理員全域啟停，原文「If an admin disables a feature globally, users cannot enable it for themselves」，使用者在 Settings › Preferences 只能開關管理員已開的功能。模型可在 Admin Panel › Settings › Models 隱藏（摘，搜尋結果）；連線層級的啟停開關只見搜尋摘要片段，未核實。
- **LibreChat**（https://www.librechat.ai/docs/configuration/dotenv 、https://www.librechat.ai/docs/configuration/librechat_yaml/object_structure/interface ）：環境變數 `ENDPOINTS`「Comma-separated list of available endpoints」決定可用端點；OpenAI／Anthropic 金鑰留空即停用該端點；`interface.webSearch`（布林，預設 `true`）開關輸入框的 Web Search 工具，且已改由 Admin Panel 權限管理；`modelSelect: false` 隱藏模型選擇器。
- 對應與裁剪：本專案單人本機、使用者即管理員，兩層合為一層使用者設定。LibreChat 的端點清單是啟動設定、要重啟才生效，本卡改為執行期可寫（D3、D6）；「留空金鑰＝停用」即本專案現況的「刪金鑰」，本卡把啟停與金鑰拆開（D9）。兩家的搜尋開關都是全域功能層級，與 D5 一致；Claude.ai 為逐對話開關（設定頁對標研究 [A8摘]），列 followup。兩家文件都沒有寫「設定讀不出時的保守值」，D4 依本專案 fail-closed 紀律自定。

## Goals / Non-Goals

**Goals:** 使用者可停用任一家雲端供應商，停用後任何路徑對該家零呼叫（含模型清單、連線測試、探針 CLI）；使用者可關閉連網搜尋；設定讀不出時不出境；所有雲端呼叫仍只經 `egress`，並有架構測試守住「停用檢查不可被繞過」；稽核不含原文。

**Non-Goals:** 逐會話或逐則搜尋開關；停用本地 Ollama；改判定、遮罩或路由口徑；刪除或搬移金鑰；多使用者權限。

## Decisions

### D1 停用檢查放在 egress 咽喉，`controls` 為必填參數

| 選項 | 做法 | 優點 | 缺點 |
|---|---|---|---|
| A（採用） | `egress` 三入口加 keyword-only、無預設值的 `controls`；入口第一句即 `snapshot = require_enabled(controls, provider)`：由它取**一次**快照、檢查啟停（停用或不可用即拋 `DispatchFailure`），並回傳該快照；之後的 `web_search` 只用回傳的 `snapshot.web_search`，函式內不得再取快照。`dispatch` 的 `provider` 為 `target.provider`，為 `ollama` 時只回傳快照、不拒絕（本地不出境）。皆在 `get_secret` 前 | 與既有「只有 egress 可碰轉接器與金鑰」同一層；呼叫點忘了傳 ⇒ `TypeError`，不會默默放行 | 所有呼叫點與 13 處測試要改簽名 |
| B | 端點層（`app.py`、`api/conversations.py`）先檢查 | 不動 egress 簽名 | 新增出境入口時容易漏；違背單一咽喉 |
| C | 轉接器（`providers.py`）內檢查 | 最靠近網路 | 轉接器不該知道使用者設定；探針 CLI 與測試直接呼叫轉接器時繞不過也測不乾淨 |

另加 AST 架構測試：`egress.py` 中凡呼叫 `call_provider`、`list_provider_models`、`probe_provider_capabilities` 的函式，函式本體第一句（docstring 之後）必須是 `snapshot = require_enabled(controls, <該函式實際的 provider 變數>)`，且函式內不得另有 `controls.snapshot(` 呼叫（保證啟停與搜尋值出自同一份快照，對齊 cloud-web-search MODIFIED「取自同一份控制快照」）；`dispatch`、`provider_metadata`、`probe_capabilities` 的 `controls` 參數不得有預設值。

證偽：可證偽。驗收 M-150～M-153：三家 × `/v1/chat`（SAFE、SENSITIVE、HIGH_RISK）、會話、模型清單、連線測試、探針 CLI 停用後假轉接器計數皆 0；變異實錄——刪任一入口的 `require_enabled`、給 `controls` 補預設值 `None`、把 `require_enabled` 包進死分支、改傳錯的 provider，架構測試皆轉紅（實作輪附 `probes/architecture_mutation_probe.py` 擴充後的原樣輸出）。

### D2 選到停用者的語意：一律 409、不降級、不改送

雲端目標停用時，`dispatch` 入口即拒（`PROVIDER_DISABLED`，409），不看風險等級；`HIGH_RISK` 原本可本地回答者也拒。理由：(1) 判斷只依 `target` 與設定，確定性、易測；(2) 若對 HIGH_RISK 放行本地、SAFE 卻拒，使用者會看到同一個目標時好時壞；(3) 自動改送另一家雲端等於替使用者選出境目的地，違背 ADR-0005「最終出境權在使用者」；自動改本地雖不出境，但改變使用者選的回答者，且會話 `target` 會被寫成使用者沒選的值。會話路徑：會話 `target` 照 `reserve` 記為本輪所選（`history.py:249` 無條件寫入），`dispatch` 拒絕後輪次 `failed`、`error_code=PROVIDER_DISABLED`；gateway 不另行回寫 `target`，也不自動改送。

證偽：可證偽。M-150、M-151：停用 `anthropic` 後 `/v1/chat` 與會話送 SAFE、HIGH_RISK 訊息皆 409／輪次 failed，三家轉接器與本地 `answer` 呼叫次數皆 0。

### D3 持久化：獨立 JSON 檔、原子寫入

| 選項 | 做法 | 優點 | 缺點 |
|---|---|---|---|
| A（採用） | `<data_dir>/settings/provider-controls.json`（目錄以 `secure_directory` 建立，與 settings-risk-action 的 `<data_dir>/settings/` 布局一致），`{"version":1,"web_search":bool,"providers":{"openai":bool,"gemini":bool,"anthropic":bool}}`；寫入順序＝同目錄暫存檔寫入、`fsync`、**暫存檔先過 `secure_file(created=True)`**、`os.replace`、目錄 `fsync`（ACL 不合時正式檔從未被替換）；`threading.Lock` 串行化 PUT | 不動 SQLite 結構（無 migration）；不依賴主金鑰（金鑰庫不可用時仍可讀設定、仍可停用）；不與並行 S 卡（settings-risk-action、custom-instructions、history-data-controls）爭 `SCHEMA_VERSION` | 不加密、無竄改偵測 |
| B | 金鑰庫 SQLite 新表 | 沿用加密與完整性檢查 | 要 migration（`vault.py` `SCHEMA_VERSION` 1→2）；並行卡同改易衝突；主金鑰不可用時連設定都讀不到 |
| C | 環境變數 | 最簡單 | 要重啟；介面無法寫 |

證偽：不加密屬取捨，理由：內容只有四個布林，不含使用者內容或金鑰；能改寫此檔者即本機同一使用者，同權限下本來就能刪檔或改程式。原子性可證偽：M-155——寫入途中注入例外（`os.replace` 拋錯、`secure_file` 拋錯兩列）後，GET 仍回舊值、正式檔內容不變、回 503。

跨卡依賴：history-data-controls 的「刪除全部」只刪會話鍵，MUST NOT 刪除或清空 `<data_dir>/settings/`；否則刪除全部後本卡回到出廠值，使用者的停用被無聲撤銷。該卡已落稿：分支 feat/history-data-controls commit f6a37fb（其 design D6、`openspec/changes/history-data-controls/specs/persistent-conversations/spec.md:43`、`:57`、矩陣 M-144）；本卡實作輪核對其最終規格（tasks 4.5）。

### D4 讀取結果與保守值

| 狀態 | 判斷 | 行為 |
|---|---|---|
| 初值 | `create_app` 建立控制物件時、啟動載入完成前（含 `lifespan` 未執行，如不加 `with` 的 `TestClient`） | 等同不可用態 |
| 出廠值 | 檔不存在（`FileNotFoundError`），且資料目錄可用 | 三家啟用、`web_search=true`（等同現況，見未決 1） |
| 正常 | 檔存在、`secure_file` 通過、JSON 嚴格符合上式（鍵集合完全相等、值皆為 `bool`、`version==1`） | 依檔 |
| 不可用 | 其他一切：讀檔例外、ACL 不合、非 JSON、多鍵或少鍵、型別不符、`version` 不符、設定目錄未通過啟動檢查（storage-isolation 卡起改看設定組，不再看 `storage_available`） | 三家一律視為停用、`web_search=false`；雲端入口拒絕 `PROVIDER_CONTROLS_UNAVAILABLE`（503）；GET 回 503；本地照常 |

初值寫死為不可用態（三家停用、搜尋關）：只有啟動載入成功才換成檔值或出廠值；不沿用 `create_app` 先填樂觀值、`lifespan` 才載入的先例，避免載入沒跑時停用與損毀全部失效。不可用態下 PUT 仍可執行（全量覆寫），成功即恢復正常；寫入失敗維持不可用。啟動時載入一次，執行中不再讀檔，PUT 成功才換記憶體值（寫檔成功在前）。

理由：對齊 `api/rules.py:39` 先例——「未初始化」與「存在卻壞掉」分開。檔不存在是正常首次啟動，若視為全停，升級後所有使用者雲端立即不能用；檔存在卻壞掉代表使用者曾經設過（可能停用了某家），此時無法得知哪家被停用，唯一不違背使用者意圖的值是「全部停用」。搜尋關在全停下本無作用，仍寫死為 `false`，讓快照自身一致、不依賴「全停」掩護。

證偽：可證偽。M-154：寫入截斷 JSON、多一鍵、`"openai":"false"`（字串）、`version:2` 四種損毀檔各啟動一次，三家 × `/v1/chat`、模型清單呼叫次數皆 0、回 503；刪檔後啟動，三家照常（與現況同）；不加 `with` 的 `TestClient`（`lifespan` 未跑）下送雲端 SAFE 訊息，轉接器呼叫 0 次、回 503。

### D5 連網搜尋為單一全域開關

| 選項 | 做法 | 優點 | 缺點 |
|---|---|---|---|
| A（採用） | 全域 `web_search`；`dispatch` 以快照值傳 `call_provider(web_search=…)` | 不動 `ChatRequest`、`ConversationChat` 與會話冪等比對（`history.reserve`）；對標兩家皆為功能層級 | 不能只在某會話開 |
| B | 逐會話欄位 | 細 | 契約改兩個請求型別與 `Conversation`；冪等比對加欄位；舊會話紀錄要補預設值 |
| C | 逐則請求欄位 | 最細 | 同 B，且使用者每則都要決定 |

同一次 `dispatch` 的啟停判斷與搜尋值取自同一份快照，PUT 不會讓一則請求看到半新半舊的值。搜尋關時 400 單次降級自然不觸發（`providers.py:244`），`sources` 恆為空。`probe_capabilities` 本身就是搜尋探針：搜尋關時拒跑並回 CLI 固定碼 `WEB_SEARCH_DISABLED`（不進契約，CLI 專用）。

證偽：可證偽。M-156：搜尋關後三家生成請求本體無 `tools`、`include`、`tool_choice`，OpenAI `input` 不含固定附句，回應 `sources == []`；搜尋開時維持 cloud-web-search 既有驗收全綠。

### D6 API：獨立端點 `GET/PUT /v1/provider-controls`

PUT 收完整 `ProviderControls`（`additionalProperties: false`，三家與 `web_search` 皆必填），回寫入後的值；GET 回目前值，不可用時 503。同源防線（`OriginGuard`）、422 不回顯（N9、N15）照既有規則；回應帶 `Cache-Control: no-store`。不併入 `/v1/settings`：settings-risk-action 卡正為它加寫入，兩卡同改一個 schema 會在依序套用時互相覆蓋；分開後各自獨立。

證偽：屬取捨，理由：端點拆或併不改變安全性質，只影響契約衝突面；以 `contract-delta.md` 與 settings-risk-action 差異無交集為判據（實作輪套契約時 `git diff` 核對）。

### D7 前端呈現

- 設定頁新增「雲端供應商」區：三家各一個啟用開關，旁註「停用後不會送出任何請求到此供應商，金鑰保留」；「連網搜尋」開關，旁註「開啟時雲端模型可能將（遮罩後的）問題送往其搜尋服務」。改動即 PUT，失敗時回復開關並顯示錯誤。
- 對話（`App.tsx`）與會話（`Conversations.tsx`）的供應商選單：停用者 `<option disabled>` 並標「（已停用）」；目前選取或會話 `target` 為停用者時，送出鈕停用並顯示「此供應商已停用，請改選或到設定頁啟用」，不自動切換。歷史訊息（依標記重送、覆寫重送等以該輪 `target` 重送的按鈕）的目標已停用時，重送鈕同樣停用並顯示相同提示。
- 不對停用者打 `/v1/providers/{p}/models`。
- `GET /v1/provider-controls` 失敗（503、網路錯誤、解析不合）⇒ 前端視三家皆停用並顯示「無法讀取供應商設定，雲端暫停」。前端判斷只是呈現，權威在 gateway（ADR-0001 決策 2）。

證偽：可證偽。M-159：`apps/web/src` 測試——停用 `gemini` 後選單該項 `disabled`、會話 `target=gemini` 時送出鈕 `disabled` 且 `fetch` 無 `/v1/providers/gemini/models` 與聊天請求；歷史輪 `target=gemini` 時其重送鈕 `disabled`；GET 回 503 時三家皆 `disabled`。

### D8 稽核

- PUT 成功：`provider_controls web_search=on|off disabled=<逗號分隔，無則 none>`。
- 拒絕：`id=<請求 id> code=PROVIDER_DISABLED|PROVIDER_CONTROLS_UNAVAILABLE provider=<家>`，`/v1/chat`、會話、模型清單、連線測試同格式（模型清單與連線測試沒有請求 id 時以 `secrets.token_hex(8)` 產生，與現行一致）。
- 實作定案（b172bcd）：覆寫稽核行維持在出境前記（供應商失敗時內容可能已送達），遇停用或控制不可用時另記上列拒絕行，兩行共用同一請求 id；以 id 即可對出該覆寫實際未出境。
- 不記原文、標記片段、規則文字、金鑰或末四碼。

證偽：可證偽。M-158：以合成訊息 `合成稽核探針甲乙丙` 與假金鑰（`sk-` 後接全 0）跑停用拒絕與 PUT，`caplog` 全文不含兩字面量，且每行只含上列鍵。

### D9 停用與金鑰分離

停用不刪金鑰；`/v1/keys` 存刪照常（不出境）；連線測試對停用者回 409 `PROVIDER_DISABLED`。重新啟用即恢復，不必重貼金鑰。

證偽：可證偽。M-152：停用後 `PUT /v1/keys/openai` 成功、`POST /v1/providers/openai/test` 409 且轉接器 0 次；啟用後同一金鑰連線測試 200。

## 歸檔順序

本卡 `specs/egress-routing/spec.md` 以 override-three-choices v0.3 的同名 MODIFIED 條文為底再加一句，故 MUST 在 override-three-choices 之後歸檔；`cloud-web-search` 的 MODIFIED 無他卡交疊。若 override-three-choices 改稿動到該條，本卡歸檔前重新以其最終條文為底。

`specs/risk-action-setting/spec.md` 以 settings-risk-action v0.2 的 ADDED 需求「設定讀取失敗或值不合法時必須以拒絕生效」為底改寫（實作輪架構 M1：原文「照常回應 `route=BLOCK`」「高危雲端目標 MUST 回 200」與本卡控制不可用即 503 互斥），故 settings-risk-action MUST 先歸檔，本卡再歸檔；若其改稿動到該條，本卡歸檔前重新以其最終條文為底。

## 與 fail-closed 紀律的關係

本卡新增的兩個拒絕碼都在 `get_secret` 之前，不新增任何放行路徑。既有「判定器故障且無有效覆寫 ⇒ 零出境」負例不變；M-157 另加交叉：判定器故障 × 搜尋關、判定器故障 × 其他家停用，仍零出境。

## Risks / Trade-offs

- [設定檔損毀時雲端全停] → 設定頁明示原因，PUT 一次即恢復；本地不受影響。
- [執行中 PUT 不影響已過檢查的請求] → 已通過 `dispatch` 入口的雲端呼叫會照常完成（最長 `CHAT_TIMEOUT`=60 秒，`providers.py:33`）；設定頁旁註「對之後送出的訊息生效」。
- [設定檔無竄改偵測] → 見 D3 取捨。
- [HIGH_RISK 選停用者時不本地回答] → 見 D2；使用者改選本地即可。
- [契約錯誤碼列舉新增兩值] → 舊前端遇未知碼會當無效回應；本卡前端同批更新。

## Migration Plan

無資料遷移。首次啟動檔不存在即出廠值。回滾：移除程式後殘留的 `settings/provider-controls.json` 不被讀取，行為回到現況（搜尋開、三家可用）——回滾會使使用者的停用失效，回滾說明須明示。
