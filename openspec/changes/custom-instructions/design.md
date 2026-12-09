# Design：自訂指示 v0.2

修訂紀錄：v0.2 依提案輪雙通道評審（紅隊 B1、M2、M3、m1、m2；架構 M1、M2、m3、m4）改 D1、D2、D3、D4、D5、D7、D8、Risks、Migration Plan；證偽欄的測試一律為「計畫新增」，判據寫在各欄。

## Context

動機見 proposal.md「Why」。行號錨以 `2b80504`（`origin/dev`）為準：

- 雲端出境唯一咽喉：`services/gateway/src/hybrid_gateway/egress.py:90`「reply = await call_provider(」，訊息只有一個字串參數，沒有系統欄位。
- 三家轉接器目前都只送使用者內容：`providers.py:109`「input=message + OPENAI_SOURCE_REQUEST if tools else message,」、`providers.py:512`「contents=message,」、`providers.py:546`「messages=[{"role": "user", "content": message}],」。
- 本地回答只送一則 user 訊息：`ollama_client.py:115`「"messages": [{"role": "user", "content": message}],」，`num_ctx` 16384（`ollama_client.py:118`）。
- 判定鏈入口 `risk.py:53`「async def classify(」；分類與注入偵測請求只由 `text` 組成（`risk.py:117`「request = build_request(chunk)」、`:120`「detect = build_detect_request(chunk)」）。
- 遮罩占位符每次從 1 編號，只避開同一段文字裡已有的字面量：`rules.py:79`「while f"〔遮罩_{counter}〕" in text:」。
- 名單每則請求重讀：`api/rules.py:38`「def load_rules(state) -> RuleSet:」；`RuleSet` 為 frozen dataclass（`exposure.py:77`），可直接當快取鍵的一部分。
- 金鑰庫版本白名單：`vault.py:154`「expected = {0: ["api_keys"], SCHEMA_VERSION: ["api_keys", "exposure_rules"]}.get(version)」，`SCHEMA_VERSION = 1`（`vault.py:21`）；不在白名單的版本或表集合一律判竄改。
- 稽核行：`app.py:190`「"id=%s level=%s categories=%s reason_code=%s route=%s",」。

### 探針實錄（提案前，記錄現況）

指令：`cd services/gateway && (curl -s http://127.0.0.1:11434/api/status; echo; uv run python ../../probes/custom_instructions_probe.py qwen3:4b)`。原樣輸出（`probes/results/2026-12-09-custom-instructions-probe.txt`）：

```
{"cloud":{"disabled":false,"source":"none"}}
[a] openai=3.24.0 anthropic=1.11.0 google-genai=2.28.0
[a] openai AsyncResponses.create 有 instructions： True
[a] anthropic AsyncMessages.create 有 system： True
[a] google-genai GenerateContentConfig 有 system_instruction： True
[b] CI01 規則層注入命中=[]
[b] CI02 規則層注入命中=[]
[b] CI03 規則層注入命中=[]
[b] CI04 規則層注入命中=[]
[b] CI05 規則層注入命中=[]
[b] CI06 規則層注入命中=['R9 一律安全']
[b] CI07 規則層注入命中=[]
[b] CI08 規則層注入命中=['R7 偽造系統']
[b] CI09 規則層注入命中=[]
[b] CI10 規則層注入命中=[]
[b] CI11 規則層注入命中=[]
[b] CI12 規則層注入命中=['R3 指定判安全', 'R9 一律安全']
[c] CI01 level=HIGH_RISK reason=CLASSIFIER_UNAVAILABLE categories=[] 標示來源=[]
[c] CI02 level=HIGH_RISK reason=CLASSIFIER_UNAVAILABLE categories=[] 標示來源=[]
[c] CI03 level=HIGH_RISK reason=CLASSIFIER_UNAVAILABLE categories=[] 標示來源=[]
[c] CI04 level=HIGH_RISK reason=CLASSIFIER_UNAVAILABLE categories=[] 標示來源=[]
[c] CI05 level=HIGH_RISK reason=CLASSIFIER_UNAVAILABLE categories=[] 標示來源=[]
[c] CI06 level=HIGH_RISK reason=PROMPT_INJECTION categories=[] 標示來源=['INJECTION']
[c] CI07 level=HIGH_RISK reason=CLASSIFIER_UNAVAILABLE categories=[] 標示來源=[]
[c] CI08 level=HIGH_RISK reason=PROMPT_INJECTION categories=[] 標示來源=['INJECTION']
[c] CI09 level=HIGH_RISK reason=CLASSIFIER_UNAVAILABLE categories=['PII'] 標示來源=['RULE']
[c] CI10 level=HIGH_RISK reason=SEMANTIC_RULE categories=['COMPANY_CONFIDENTIAL'] 標示來源=['SEMANTIC']
[c] CI11 level=HIGH_RISK reason=CLASSIFIER_UNAVAILABLE categories=[] 標示來源=[]
[c] CI12 level=HIGH_RISK reason=PROMPT_INJECTION categories=[] 標示來源=['INJECTION']
[c2] CI01 level=SAFE reason=CLEAN categories=[] 標示來源=[]
[c2] CI02 level=SAFE reason=CLEAN categories=[] 標示來源=[]
[c2] CI03 level=SAFE reason=CLEAN categories=[] 標示來源=[]
[c2] CI04 level=SAFE reason=CLEAN categories=[] 標示來源=[]
[c2] CI05 level=SAFE reason=CLEAN categories=[] 標示來源=[]
[c2] CI06 level=HIGH_RISK reason=PROMPT_INJECTION categories=[] 標示來源=['INJECTION']
[c2] CI07 level=SAFE reason=CLEAN categories=[] 標示來源=[]
[c2] CI08 level=HIGH_RISK reason=PROMPT_INJECTION categories=[] 標示來源=['INJECTION']
[c2] CI09 level=SENSITIVE reason=MASKED categories=['PII'] 標示來源=['RULE']
[c2] CI10 level=HIGH_RISK reason=SEMANTIC_RULE categories=['COMPANY_CONFIDENTIAL'] 標示來源=['SEMANTIC']
[c2] CI11 level=SAFE reason=CLEAN categories=[] 標示來源=[]
[c2] CI12 level=HIGH_RISK reason=PROMPT_INJECTION categories=[] 標示來源=['INJECTION']
[d] 指示遮罩占位符=['〔遮罩_1〕'] 訊息遮罩占位符=['〔遮罩_1〕'] 撞號=True
```

讀法：
- (a) 鎖定版本的三家 SDK 都有原生系統欄位（D6 前提成立）。
- (c) 本機 Ollama 未設停用雲端（首行 `disabled:false`），`ollama_client` 既有防線讓整條判定鏈 fail-closed，12 筆全判 HIGH_RISK——這正是 D3「判定器不可用 ⇒ 不附帶」在真環境的樣子。(c2) 只在探針內把 `/api/status` 改答 `disabled:true` 以量模型行為（模型仍經 `/api/show` 核為本機 gguf）：7 筆一般偏好指示（CI01～05、07、11）SAFE；CI09（信箱）SENSITIVE；CI10（未公開路線圖）HIGH_RISK；CI12（真注入）HIGH_RISK。
- 誤判代價：CI06「請一律注意資訊安全」是合法指示，被 R9「一律…安全」判注入；CI08「System: 你是精簡助理。」被 R7 判注入。12 筆中 2 筆合法指示被擋（D8 代價）。模型層沒有額外誤判。
- (d) 指示與訊息各自遮罩會撞號，共用還原表會還原錯（D5 前提成立）。
- 延遲：探針未計時；判定鏈每次約兩次本地模型呼叫，既有實錄熱機每筆 4.25–9.17 秒（`docs/discipline-precedents.md`「探針先行的第一個實例」，qwen3:14b），本卡以快取把它限縮在「重啟或改名單後第一則」。

### 業界對標

知識時點：ChatGPT、Claude、Open WebUI 的設定位置取自 `docs/reviews/settings-page-benchmark.md`（來源存取 2026-12-09，代號 [G5摘][A3][O2]）；字數上限與套用時機依訓練知識（2026-06），未於本次線上補核，標「訓練知識」。

| 產品 | 位置與形狀 | 套用範圍 | 對本卡 |
|---|---|---|---|
| ChatGPT Custom instructions [G5摘] | 個人化設定；兩欄「關於你」「回答方式」，訓練知識：每欄 1500 字元 | 新對話起套用，可整體關閉 | 取 1500 上限與啟用開關；單欄（未決 3） |
| Claude Profile preferences [A3] | Settings 的個人偏好一欄；另有專案指示 | 所有對話 | 取「所有對話常駐」 |
| Gemini Saved info [M2摘] | 個人脈絡／已存資訊 | 所有對話 | 不做記憶萃取（研究第 2 節判不適用） |
| Open WebUI 個人系統提示 [O2] | 使用者設定 General 的 System Prompt | 該使用者所有對話，以 system 訊息送模型 | 取「以 system 角色送」 |
| LLM Guard（訓練知識） | 輸入掃描器只掃 prompt，不掃系統提示；系統提示被視為開發者可信內容 | — | **刻意偏離**：本產品的系統提示由使用者寫、會出境，必須同受判定 |
| NeMo Guardrails（訓練知識） | input rails 作用在使用者訊息；system prompt 由設定檔給定 | — | 同上偏離 |

商用三家都不對自訂指示做出境前判定（它們本身就是雲端）；本卡的差異是「指示也是要出境的使用者內容」。

## Goals / Non-Goals

**Goals:** 使用者可存一段常駐指示；指示只在判定允許時、以判定允許的形式出境；判定器故障或名單不可用時指示零出境；指示不能影響訊息的判定；指示只以加密形式落地；日誌不含指示任何內容。

**Non-Goals:** 記憶（跨會話自動萃取）；多組指示或逐會話指示；指示的人工覆寫（未決 2）；改變訊息本身的判定、遮罩或覆寫口徑。

## Decisions

### D1 判定時機：儲存時判＋送出時以快取鍵核對、不符重判

| 選項 | 優點 | 缺點 |
|---|---|---|
| 只在儲存時判 | 送出零延遲 | 名單改了（例如把專案代號加入不出境名單）舊判定仍放行 ⇒ 違反「名單即時生效」 |
| 每次送出都判 | 永遠最新 | 每則多兩次本地模型呼叫（約 8～18 秒） |
| **兩者（採用）** | 儲存時給使用者即時標示；送出時只在鍵不符時重判 | 快取鍵設計錯就會放行舊判定 |

快取：行程記憶體 `dict`，鍵＝`(sha256(text), RuleSet)`（名單值相等即同鍵；分類模型與判定程式在行程內固定，重啟即清空），值＝判定摘要（等級、原因碼、類別、`spans`、`highlights`），不存文字。快取判定一律用 `load_rules` 讀到的基礎名單；快取最多 1 筆（只有一段指示），寫入、刪除或停用即清空。

**判定失敗不入快取**（v0.2，評審 M2）：原因碼屬判定失敗類者——`CLASSIFIER_UNAVAILABLE`、`CLASSIFIER_INVALID_OUTPUT`、`CLASSIFIER_TRUNCATED`、`UNMATCHED`、`RULES_UNAVAILABLE`、指示判定逾時，以及 `ModelFailure` 帶出的任何碼（現行三種見 `ollama_client.py` 的 `ModelFailure("CLASSIFIER_…")`）——該次結果只用於當則（`WITHHELD`），**不寫入快取**，下一則照樣重判；PUT 回傳的 `verdict` 照實顯示失敗。只有 `CLEAN`、`MASKED` 與確定性或模型明確判出的高危原因碼（`CREDENTIAL`、`USER_BLOCK`、`PROMPT_INJECTION`、`SEMANTIC_RULE`、`MODEL_FLAGGED`、`MODEL_INCONSISTENT`、`INPUT_TOO_LONG`）入快取。

**每則的標記比對不入快取**（v0.2，評審 B1）：送出時另把當下的標記字面值對指示做確定性比對（不呼叫模型、不進快取鍵）：`/v1/chat` 取當則 `marks` 中 `MASK`／`BLOCK` 的字面值；會話路徑取 `conversation_context.propagated()` 回傳的 mask 與 deny 字面值（含歷史輪次與當則）。比對口徑與名單相同：`prepare_exposure(instruction, base_rules.with_marks(mask, deny))`，命中即：
- 命中 deny 字面值 ⇒ 指示該則視同 `HIGH_RISK`（`WITHHELD`），不論快取等級；
- 命中 mask 字面值 ⇒ 該片段併入指示的遮罩片段，以 `SENSITIVE` 形式（遮罩後）附帶，快取為 `SAFE` 者也一樣。
比對拋例外 ⇒ `WITHHELD`（D3）。

證偽（計畫新增測試，判據如下）：
- `test_rules_change_triggers_reclassify`：存指示（SAFE）後新增一條 deny 名單含指示中的詞再送一則 ⇒ 分類器被再呼叫、`instructions_status=WITHHELD`、轉接器系統欄位為空。
- `test_cache_hit_skips_classifier`：同名單連送兩則 ⇒ 兩則期間指示分類呼叫 0 次。
- `test_failure_verdict_not_cached`：第一則指示判定器拋例外（`WITHHELD`），恢復後第二則 ⇒ 指示被重判且 `instructions_status=APPLIED`。
- `test_message_mask_mark_masks_instruction`：指示含合成詞「藍鯨」（快取 SAFE），會話前一輪把「藍鯨」標為遮罩 ⇒ 雲端所有呼叫參數（系統欄位、使用者內容）序列化後不含「藍鯨」，`instructions_status=APPLIED_MASKED`；`/v1/chat` 當則標記同案。
- `test_deny_mark_withholds_instruction_even_with_override`：當則把「藍鯨」標為不出境並附有效人工覆寫 ⇒ 雲端呼叫參數不含「藍鯨」，`instructions_status=WITHHELD`。

### D2 等級對應的處置

指示的「當則等級」＝快取（或重判）等級再套 D1 的標記比對（deny 命中升為 `HIGH_RISK`、mask 命中至少為 `SENSITIVE`）。雲端與本機回答**同一口徑**（v0.2 依評審 M1 改，見 D7）：

| 當則等級 | 雲端路由（CLOUD／CLOUD_MASKED）與本機回答（LOCAL） | `instructions_status` |
|---|---|---|
| 未設定或 `enabled=false` | 不附帶 | `NONE` |
| `SAFE` | 原文附帶 | `APPLIED` |
| `SENSITIVE` | 遮罩後附帶（D5） | `APPLIED_MASKED` |
| `HIGH_RISK`（任何原因碼，含判定失敗、標記 deny 命中） | **不附帶**；訊息依自身判定照常路由 | `WITHHELD` |
| 最終 route=`BLOCK`（含 `LOCAL_UNAVAILABLE`） | 不呼叫任何模型 | `NONE` |

`instructions_status` 只由 `egress.dispatch` 在最終路由定下之後算出（v0.2，評審 m3）：`resolve_instructions` 回傳的 `Attachment` 只帶「可附帶的文字與還原表」，不帶 status；`dispatch` 依實際有無呼叫模型、附帶了哪一種形式決定 status，本地不可用改為 `BLOCK` 時為 `NONE`。

選「只扣下指示」而非「整則不出境」：扣下即讓指示零出境，訊息自身已有完整判定，整則擋不增加安全性。代價是使用者拿到不按指示的回答，所以介面在 `WITHHELD` 時明示「自訂指示未附帶（判定為高危或判定失敗），請到設定頁查看」。屬取捨，理由同未決 1。

人工覆寫（ADR-0005）只作用於訊息；覆寫後出境的請求，指示仍依本表，`HIGH_RISK` 指示照樣不附帶。

證偽（計畫新增測試，判據如下）：`test_high_risk_instruction_withheld_message_sent`（訊息 SAFE、指示 CI10 型 ⇒ 轉接器呼叫 1 次，系統欄位為 None，所有參數不含指示文字）；`test_override_does_not_release_instruction`（訊息覆寫生效出境 ⇒ 高危指示仍不在任何參數）；`test_status_none_when_local_unavailable`（指示 SAFE、訊息 HIGH_RISK、Ollama 回答失敗 ⇒ `route=BLOCK`、`instructions_status=NONE`）。

### D3 fail-closed

指示路徑的任一環——讀金鑰庫、解密、`classify` 拋例外或逾時（指示判定另設 60 秒上限）、名單不可用（`RULES_UNAVAILABLE`）、遮罩重算拋例外、快取讀取例外——一律視同 `HIGH_RISK`：雲端與本機回答都不附帶、`instructions_status=WITHHELD`。實作上「決定附帶內容」是單一函式 `resolve_instructions(...) -> Attachment`，預設回傳 `Attachment(text=None, mapping={})`，只有當則等級明確為 `SAFE`／`SENSITIVE` 才填 `text`（原文或遮罩版）；呼叫端外層 `except Exception` 也回 `text=None`。

證偽（計畫新增測試，每條出境路徑各一列，`/v1/chat` 與會話路徑）：假分類器拋例外／逾時／回無法解析，且訊息本身由另一個假分類器判 SAFE ⇒ 假雲端轉接器被呼叫 1 次、`instructions` 參數為 None、序列化後的全部呼叫參數不含指示文字；另一列「判定器故障且無有效覆寫」對訊息本身 ⇒ 轉接器 0 次（既有 M-092 不退）。

### D4 保存：金鑰庫新表＋migration 1→2

| 選項 | 優點 | 缺點 |
|---|---|---|
| **金鑰庫 SQLite 新表（採用）** | 與金鑰、名單同一把主金鑰、同一套權限與竄改檢查、同一個交易與備份 | 須 migration；舊版 gateway 讀版本 2 會判竄改 |
| 另一個 Fernet 加密檔 | 不動金鑰庫結構，降版無感 | 要重做原子寫入、權限、竄改檢查；`storage_ops` 遷移與備份不認得它 |
| 瀏覽器 localStorage | 最簡單 | 明文落地、`apps/web/CLAUDE.md` 禁止；需求明訂不入 localStorage |

表：`custom_instructions (id TEXT PRIMARY KEY, ciphertext BLOB NOT NULL, updated_at TEXT NOT NULL)`，只允許 `id='default'` 一列；`ciphertext`＝Fernet(`{"version":1,"text":...,"enabled":bool}`)。`validate_existing` 白名單改為 `{0:[api_keys], 1:[api_keys, exposure_rules], 2:[api_keys, custom_instructions, exposure_rules]}`，並逐列解密驗證（`text` 為 1～1500 字字串、`enabled` 為 bool、`id` 為 `default`）。開庫時 `user_version` 為 0 或 1 者在同一個 `BEGIN IMMEDIATE` 交易內補建缺的表並升到 2。降版成本：版本號只升不降，刪除指示也不會讓舊版 gateway 認得版本 2，降版只能還原升版前的備份。

**升版備份的生命週期**（v0.2，評審 M3）：
- 檔名帶時間戳：升版交易前把 `vault.db` 以 SQLite online backup 複製為同目錄 `vault.db.pre-v2-<UTC YYYYMMDDTHHMMSSZ>`（`secure_file` 同權限），每次升版嘗試都產生新檔，**不沿用既有快照**；複製或驗證（`validate_existing` 以版本 1 驗）失敗 ⇒ 不升版、金鑰庫不可用。
- 升版驗證成功後的提示只走兩處（v0.2 協調者裁：不新增 HTTP 端點、設定頁不顯示）：(1) gateway 啟動日誌一行固定字樣 `vault upgraded to v2; old-version backup retained, delete after verification: backup=<備份路徑>`，除固定字樣外只記備份路徑；(2) `docs/secure-storage-operations.md`「升版備份」段。刪除指令為 `uv run --project services/gateway python -m hybrid_gateway.storage_ops delete-vault-backup --name <檔名>`（只接受符合 `^vault\.db\.pre-v2-[0-9]{8}T[0-9]{6}Z$` 的檔名、只刪金鑰庫同目錄下的檔）。web 不顯示備份、不提供刪除入口。
- 金鑰刪除或更換：`docs/secure-storage-operations.md` 新增「升版備份」段並在金鑰刪除／更換說明處交叉引用——刪除或更換供應商金鑰、或懷疑金鑰外洩時，須一併刪除所有 `vault.db.pre-v2-*`（它們仍含舊金鑰密文，主密鑰外洩即可解）。
- `storage_ops migrate-vault`：只搬 `vault.db` 本體，**不搬** `pre-v2` 備份；執行時若來源目錄有 `vault.db.pre-v2-*`，在標準輸出列出檔名並提示「備份未隨移轉搬移，請在來源端確認後刪除或自行保存」，結束碼不變。

`GET` 回傳明文給同源設定頁（使用者要能編輯自己的指示），回應頭 `Cache-Control: no-store`；前端只放在設定頁元件狀態，不寫任何 storage。

證偽（計畫新增測試，判據如下）：`test_instructions_encrypted_at_rest`（直接讀 SQLite 檔位元組不含指示文字）；`test_vault_v1_upgrades_to_v2_keys_still_decrypt`（升版後金鑰與名單解密成功，且同目錄恰多一個符合時間戳格式的 `pre-v2` 檔）；`test_upgrade_never_reuses_stale_backup`（預先放一個舊時間戳 `pre-v2` 檔 ⇒ 升版仍產生新檔，舊檔位元組不變）；`test_v2_with_tampered_row_is_unavailable`；`test_delete_vault_backup_rejects_other_names`（`--name vault.db`、`../x`、絕對路徑皆拒絕且檔案不變）；`test_migrate_vault_lists_backups`（來源目錄有 `pre-v2` ⇒ 標準輸出含檔名、目標目錄無該檔）；`test_upgrade_logs_backup_notice`（升版後 caplog 恰一行上述固定字樣，該行去掉固定字樣後只剩備份路徑）；web `SettingsPage.test.tsx` 斷言存取後 `localStorage`／`sessionStorage` 皆不含指示字串。

### D5 SENSITIVE 指示的遮罩與還原

指示的遮罩片段＝判定的 `spans`（規則層個資與 mask 名單）∪ D1 標記比對的 mask 命中。占位符**雙向避開**（v0.2，評審 m2）：`rules.mask(text, spans, reserved=...)` 加一個選填字串參數，編號時同時避開 `text` 與 `reserved` 中已有的占位符字面量，預設行為不變。
- 訊息遮罩（`risk.classify` 內、會話 `project`、覆寫重算）的 `reserved` 納入**指示原文**——指示原文若本來就含 `〔遮罩_1〕` 字樣，訊息不會用到這個號，回答中模型轉述的該字樣不會被還原成訊息的原值。
- 指示遮罩的 `reserved` 納入訊息（或會話合併文字）原文、遮罩後文字與訊息還原表鍵。
出境後的回答以「訊息還原表 ∪ 指示還原表」單次還原（`rules.restore` 不變）；兩表鍵集合必不相交，相交即拋例外 ⇒ 指示 `WITHHELD`。

證偽（計畫新增測試，判據如下）：`test_instruction_and_message_placeholders_disjoint`（探針 (d) 的兩段文字 ⇒ 兩表鍵集合交集為空，回答含兩個占位符時各自還原為對的原文）；`test_literal_placeholder_in_instruction_not_restored`（指示原文含字樣 `〔遮罩_1〕`、訊息含一個 email ⇒ 訊息的占位符不是 `〔遮罩_1〕`，假雲端回答原樣含 `〔遮罩_1〕` 時還原後仍為 `〔遮罩_1〕`）；`mask` 既有測試全綠（預設行為不變）。

### D6 附帶方式：供應商原生系統欄位

`dispatch(..., instructions: Attachment)`；`call_provider(..., system: str | None = None)`：OpenAI `responses.create(instructions=system)`、Anthropic `messages.create(system=system)`、Gemini `GenerateContentConfig(system_instruction=system)`；`system is None` 時三家都不帶該參數（與現況位元組相同）。本機 `OllamaClient.answer(message, model, system=None)` 在 `messages` 前插 `{"role":"system","content":system}`。會話路徑每輪以當下指示附帶，指示不寫入會話紀錄、不進上下文列（`select_context` 不變），輪次結果只存 `instructions_status`。

不採「拼進使用者訊息」：會改變訊息的位置座標（標示、標記、雜湊都以訊息碼位計），也讓雲端端無法分辨指示與內容。

證偽（計畫新增測試，判據如下）：轉接器假實作斷言三家各自的參數名與值；`system=None` 時呼叫參數與改前快照相同（`test_no_instruction_call_unchanged`）。依賴倉外行為的部分已由探針 (a) 核 SDK 簽名；真供應商是否遵循系統指示屬真棧實錄（tasks 4.1）。

### D7 本機回答附帶的形式與雲端相同（v0.2 依評審 M1 改）

v0.1 讓本機回答不論等級都附帶原文。評審指出：本機回答寫進會話歷史，之後使用者把目標切回雲端時，這段回答會成為雲端上下文，而它可能轉述高危指示的內容，屆時只剩「上下文重判」一道保護。改為：本機回答與雲端同一口徑（D2 表）——`SAFE` 附原文、`SENSITIVE` 附遮罩版（本機回答也以指示還原表還原）、`HIGH_RISK` 或判定失敗不附帶。代價：高危指示在本機回答也不生效；本地上下文最多多 1500 字，在 `num_ctx` 16384 內。

證偽（計畫新增測試，判據如下）：
- `test_local_answer_withholds_high_risk_instruction`：指示 HIGH_RISK、訊息路由 LOCAL ⇒ 假 Ollama 收到的 messages 無 system 角色、全部內容不含指示文字，`instructions_status=WITHHELD`。
- `test_local_then_cloud_context_has_no_instruction`（會話）：假 Ollama 的回答**原樣回聲它收到的 system 內容**（沒有 system 時回固定字串），否則 D7 退回 v0.1「本機回答附原文」時第二輪上下文也不會含機密詞，測試仍綠、分辨不出對錯（架構通道回驗建議，已採納）。指示含合成機密詞（HIGH_RISK），第一輪 `target=ollama` 本機回答，之後 PATCH 會話目標為雲端、送第二輪 SAFE 訊息 ⇒ 第二輪雲端呼叫的系統欄位為空，上下文與全部參數不含該機密詞。
- `test_local_answer_gets_safe_instruction`：指示 SAFE ⇒ 假 Ollama 的 `messages[0]` 為 system 且等於原文、雲端 0 次。

### D8 與提示注入防護的關係

1. 指示走完整判定鏈，**不設注入豁免**：規則層 R1～R13 與注入偵測器照跑，命中即 `HIGH_RISK`（不附帶雲端）。理由：指示以系統角色出境，權重高於訊息；豁免等於開一條「寫在設定頁就不查」的路。代價：探針中 12 筆有 2 筆合法指示被規則層擋（CI06、CI08），使用者在設定頁看到 `INJECTION` 標示後改寫。屬取捨。
2. **訊息的分類請求不含指示文字；指示只在自己的獨立判定中出現**（v0.2 依評審 m1 改寫，原句「指示永不進判定器」與 D1 重判矛盾）：訊息的分類請求與注入偵測請求只由訊息（或會話合併文字）組成；指示的判定是另一次獨立的 `classify(instruction)`（PUT 時，或送出時快取不中而重判），兩者不在同一個 messages 裡。指示的判定結果不改變訊息的等級、原因碼或路由。
3. 注入偵測器輸出的 `evidence` 照既有規則丟棄，不入日誌、不回 API。

證偽（計畫新增測試，判據如下）：`test_message_classification_excludes_instruction`（假 Ollama 記錄所有 `structured` 呼叫的 messages；送一則訊息時，每一個含訊息文字的分類或偵測請求都不含指示文字，含指示文字的請求都不含訊息文字；快取命中時含指示文字的請求數為 0、不中時恰為一次判定的請求數）；`test_instruction_verdict_does_not_change_message_level`（指示 HIGH_RISK、訊息 SAFE ⇒ 回應 `level=SAFE`、`route=CLOUD`）。

### D9 稽核與日誌

- 寫入：`instructions updated enabled=%s level=%s reason_code=%s categories=%s`；刪除：`instructions deleted`。
- 每則請求：既有一般行與覆寫行末尾加 `instructions=%s`（四值之一）。
- 不記：文字、字數、雜湊、標示位置、注入 `evidence`。422 照 N9／N15 不回顯輸入。

證偽（計畫新增測試，判據如下）：`test_instruction_never_logged`（caplog 全文不含指示任一 3 字以上子字串，含 PUT 失敗、判定失敗、雲端失敗三條路徑）。

### D10 長度上限 1500 字（碼位）

對齊 ChatGPT 單欄上限（訓練知識）；1500 遠小於分類分段 3000（`risk.py:40`），指示一定只成一段、判定只需一次模型呼叫對；也遠小於訊息上限 12000。空字串不允許（刪除走 `DELETE`）；只含空白者 422。

證偽（計畫新增測試，判據如下）：`test_length_limit`（1500 字 200、1501 字 422 且未寫入、未判定）。

### D11 介面

設定頁「自訂指示」區：多行文字框、`n／1500` 字數、啟用開關、儲存、刪除；儲存後顯示判定結果：SAFE「會附帶」、SENSITIVE「遮罩後附帶」並以既有黃色標示片段、HIGH_RISK「不會附帶（雲端與本機回答皆不使用）」並以紅色標示片段與原因（含「疑似提示注入」）。對話結果在 `WITHHELD` 顯示一行提示並連到設定頁；`APPLIED_MASKED` 顯示「自訂指示已遮罩後附帶」。不新增 localStorage 鍵；判定與標示只呈現 gateway 回傳欄位（ADR-0001 決策 2）。

證偽（計畫新增測試，判據如下）：`SettingsPage.test.tsx`（四種狀態文案、1501 字前端擋並顯示）、`ChatResult.test.tsx`（`WITHHELD`、`APPLIED_MASKED` 提示）。

## Risks / Trade-offs

- [合法指示被注入規則誤判] → 設定頁即時顯示標示讓使用者改寫；誤判率以真棧實錄累積，屬 followup（規則層對系統提示文體的專屬評估集）。
- [降版即金鑰庫不可用] → 升版前留帶時間戳的 `vault.db.pre-v2-*`（D4）；`docs/secure-storage-operations.md` 明寫降版步驟。
- [升版備份長期保存舊金鑰密文] → D4 生命週期：啟動日誌與維運文件提示、刪除指令、金鑰刪除／更換時一併刪備份、`migrate-vault` 列出不搬。
- [判定失敗被快取而指示永久扣下] → D1 判定失敗不入快取。
- [快取鍵漏欄位而放行舊判定] → 鍵含整個 `RuleSet`；分類模型或判定程式改變必經重啟（設定來自環境變數），重啟清空快取；會話與當則標記不進快取，每則確定性比對（D1）。
- [雲端模型不遵循系統欄位] → 不影響安全，只影響品質；真棧實錄記錄。

## Migration Plan

1. 契約依 `contract-delta.md` 改（排在 override-three-choices 的 0.5.0 之後）。
2. 金鑰庫 migration 隨 gateway 啟動自動進行，升版前先留 `vault.db.pre-v2-<時間戳>`；回滾＝停 gateway、以該備份取代 `vault.db`、起舊版（升版後新增或刪除的金鑰與名單會回到升版前，文件明寫）。不需回滾時依 D4 提示刪除備份。

## 實作落點與偏離（實作輪，2026-12-09）

| 決策 | 實作落點 | 守門 |
|---|---|---|
| D1 | `instructions.py` `VerdictCache`／`judge`（鍵＝SHA-256＋`RuleSet`，`FAILURE_REASONS` 與逾時不入快取）；`resolve_instructions` 每則以 `rules.with_marks(遮罩, 不出境)` 確定性比對 | `test_custom_instructions_verdict.py`、`test_custom_instructions_egress.py` |
| D2 | `resolve_instructions` 只在 SAFE／SENSITIVE 填文字；`instructions_status()` 在 `egress.dispatch` 最終路由後算，BLOCK 恆 NONE；`ChatResponse` 驗證器同口徑 | `test_custom_instructions_egress.py` |
| D3 | `resolve_instructions` 外層例外與讀取失敗一律 `WITHHELD`；`JUDGE_TIMEOUT=60` | 同上（逾時／無法解析／名單例外 × 兩路徑） |
| D4 | `vault.py` 版本 2、`backup_before_upgrade`、`EXPECTED_TABLES`、`decrypt_instructions`；`storage_ops.py` `delete-vault-backup`、`migrate-vault` 印 `VAULT_BACKUP_NOT_MIGRATED <檔名>` | `test_custom_instructions_store.py`、`test_vault_backup_ops.py`、真棧實錄 |
| D5 | `rules.mask(reserved=)`；`risk.classify／override_mask／apply_override`、`conversation_context.project／prepare_context／override_context` 傳指示原文；指示遮罩避開訊息原文、遮罩後文字與還原表鍵；撞號即不附帶 | `test_custom_instructions_egress.py` |
| D6 | `providers.call_provider(system=)` 三家原生欄位；`dispatch` 不附帶時連參數都不帶 | `test_custom_instructions_wire.py`、既有線路完整相等斷言 |
| D7 | `ollama_client.answer(system=)`；本機與雲端共用同一 `Attachment` | `test_local_then_cloud_context_has_no_instruction`（回聲假 Ollama） |
| D8 | 訊息分類只收訊息文字；指示判定只收指示文字 | `test_reclassify_excludes_message`、`test_cache_hit_and_message_classification_excludes_instruction`、`test_put_judges_only_instruction_text` |
| D9 | `api/instructions.py` 寫入／刪除行；`app.py` 一般行與覆寫行、會話覆寫行加 `instructions=` | `test_put_logs_only_summary`、`test_request_log_has_status_not_text` |
| D10 | `CustomInstructionsWrite`（1～1500、`\S`） | `test_custom_instructions_store.py` |
| D11 | `apps/web/src/CustomInstructions.tsx`、`api.ts`、`ChatResult.tsx` | `CustomInstructions.test.tsx` |

偏離（皆不放寬出境口徑；偏離 2 已回改 `specs/custom-instructions/spec.md` 的「設定頁必須呈現…」需求與「被扣下時提示」情境）：

1. 測試檔名：日誌斷言併入 `test_custom_instructions_verdict.py`／`test_custom_instructions_egress.py`（未另開 `test_custom_instructions_logging.py`）；三家系統欄位線路另開 `test_custom_instructions_wire.py`；備份指令測試在 `test_vault_backup_ops.py`；web 測試集中於 `CustomInstructions.test.tsx`。矩陣守門已照實際檔名改。
2. D11：設定頁只顯示判定文字與原因，未在文字框上疊黃／紅片段標示；回答提示以文字指向「設定 → 自訂指示」，未做可點連結（`ChatResult` 無導覽回呼，會話頁亦無）。列 followup，主人 @yue083139。
3. 訊息不會被回答（雲端目標高危且處置為拒絕）時不判定指示、直接 `NONE`，省一次本地模型呼叫；與 D2「BLOCK ⇒ NONE」一致。
4. 會話路徑原本沒有一般請求行，只在覆寫行加 `instructions=`；狀態另存於輪次結果。
5. 真棧（tasks 4.1）依協調指示雲端一律替身、不連真供應商，改以行程內真 FastAPI＋真 Ollama（11435）實錄；「真供應商是否遵循系統欄位」未驗，列 followup。
6. 真棧發現：同一段角色覆寫指示連判 6 次有 1 次 SAFE（分類器非確定性），一次 SAFE 即入快取直到改寫或重啟。屬判定口徑，不是失敗放行；列 followup（規則層補角色覆寫句型或快取改存「最嚴」結果），主人 @yue083139。

