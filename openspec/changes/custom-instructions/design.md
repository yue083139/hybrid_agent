# Design：自訂指示 v0.1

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

快取：行程記憶體 `dict`，鍵＝`(sha256(text), RuleSet)`（名單值相等即同鍵；分類模型與判定程式在行程內固定，重啟即清空），值＝判定摘要（等級、原因碼、類別、`spans`、`highlights`），不存文字。判定一律用 `load_rules` 讀到的基礎名單，不含會話標記傳播（`RuleSet.with_marks`），因為指示不屬於任何會話。快取最多 1 筆（只有一段指示），寫入、刪除或停用即清空。

證偽：`test_rules_change_triggers_reclassify`——存指示（SAFE）後新增一條 deny 名單含指示中的詞，再送一則訊息 ⇒ 分類器被再呼叫、`instructions_status=WITHHELD`、轉接器系統欄位為空；`test_cache_hit_skips_classifier`——同名單連送兩則 ⇒ 指示的分類呼叫只發生在 PUT。

### D2 等級對應的處置

| 指示等級（快取或重判） | 雲端路由（CLOUD／CLOUD_MASKED） | 本機回答（LOCAL） | `instructions_status` |
|---|---|---|---|
| 未設定或 `enabled=false` | 不附帶 | 不附帶 | `NONE` |
| `SAFE` | 原文附帶 | 原文附帶 | `APPLIED` |
| `SENSITIVE` | 遮罩後附帶（D5） | 原文附帶 | 雲端 `APPLIED_MASKED`、本機 `APPLIED` |
| `HIGH_RISK`（任何原因碼，含判定失敗） | **不附帶**；訊息依自身判定照常路由 | 原文附帶 | 雲端 `WITHHELD`、本機 `APPLIED` |
| route=`BLOCK` | 不呼叫任何模型 | — | `NONE` |

選「只扣下指示」而非「整則不出境」：扣下即讓指示零出境，訊息自身已有完整判定，整則擋不增加安全性。代價是使用者拿到不按指示的回答，所以介面在 `WITHHELD` 時明示「自訂指示未附帶（判定為高危或判定失敗），請到設定頁查看」。屬取捨，理由同未決 1。

人工覆寫（ADR-0005）只作用於訊息；覆寫後出境的請求，指示仍依本表，`HIGH_RISK` 指示照樣不附帶。

證偽：`test_high_risk_instruction_withheld_message_sent`（訊息 SAFE、指示 CI10 型 ⇒ 轉接器呼叫 1 次，系統欄位為 None，所有參數不含指示任一 deny 詞）；`test_override_does_not_release_instruction`。

### D3 fail-closed

指示路徑的任一環——讀金鑰庫、解密、`classify` 拋例外或逾時（指示判定另設 60 秒上限）、名單不可用（`RULES_UNAVAILABLE`）、遮罩重算拋例外、快取讀取例外——一律視同 `HIGH_RISK`：雲端不附帶、`instructions_status=WITHHELD`。實作上「決定附帶內容」是單一函式 `resolve_instructions(...) -> Attachment`，預設回傳 `Attachment(cloud=None, local=<原文或 None>, status=...)`，只有判定明確為 `SAFE`／`SENSITIVE` 才填 `cloud`；呼叫端外層 `except Exception` 也回 `cloud=None`。金鑰庫讀不到時本機回答也不附帶（讀不到就沒有原文）。

證偽（每條出境路徑各一列，`/v1/chat` 與會話路徑）：假分類器拋例外／逾時／回無法解析，且訊息本身由另一個假分類器判 SAFE ⇒ 假雲端轉接器被呼叫 1 次、`instructions` 參數為 None、序列化後的全部呼叫參數不含指示文字；另一列「判定器故障且無有效覆寫」對訊息本身 ⇒ 轉接器 0 次（既有 M-092 不退）。

### D4 保存：金鑰庫新表＋migration 1→2

| 選項 | 優點 | 缺點 |
|---|---|---|
| **金鑰庫 SQLite 新表（採用）** | 與金鑰、名單同一把主金鑰、同一套權限與竄改檢查、同一個交易與備份 | 須 migration；舊版 gateway 讀版本 2 會判竄改 |
| 另一個 Fernet 加密檔 | 不動金鑰庫結構，降版無感 | 要重做原子寫入、權限、竄改檢查；`storage_ops` 遷移與備份不認得它 |
| 瀏覽器 localStorage | 最簡單 | 明文落地、`apps/web/CLAUDE.md` 禁止；需求明訂不入 localStorage |

表：`custom_instructions (id TEXT PRIMARY KEY, ciphertext BLOB NOT NULL, updated_at TEXT NOT NULL)`，只允許 `id='default'` 一列；`ciphertext`＝Fernet(`{"version":1,"text":...,"enabled":bool}`)。`validate_existing` 白名單改為 `{0:[api_keys], 1:[api_keys, exposure_rules], 2:[api_keys, custom_instructions, exposure_rules]}`，並逐列解密驗證（`text` 為 1～1500 字字串、`enabled` 為 bool、`id` 為 `default`）。開庫時 `user_version` 為 0 或 1 者在同一個 `BEGIN IMMEDIATE` 交易內補建缺的表並升到 2。降版成本寫入 `docs/secure-storage-operations.md`：版本號只升不降，刪除指示也不會讓舊版 gateway 認得版本 2，降版只能還原升版前的備份。

`GET` 回傳明文給同源設定頁（使用者要能編輯自己的指示），回應頭 `Cache-Control: no-store`；前端只放在設定頁元件狀態，不寫任何 storage。

證偽：`test_instructions_encrypted_at_rest`（直接讀 SQLite 檔位元組不含指示文字）；`test_vault_v1_upgrades_to_v2_keys_still_decrypt`；`test_v2_with_tampered_row_is_unavailable`；web `SettingsPage.test.tsx` 斷言存取後 `localStorage`／`sessionStorage` 皆不含指示字串。

### D5 SENSITIVE 指示的遮罩與還原

指示的遮罩片段取自判定的 `spans`（只有規則層個資與 mask 名單，紅色不會出現在 SENSITIVE）。遮罩時占位符編號須同時避開：訊息（或會話合併文字）遮罩後的字面量、訊息的還原表鍵、指示本身既有的字面量；實作為 `rules.mask(text, spans, reserved=...)` 加一個選填參數，預設行為不變。出境後的回答以「訊息還原表 ∪ 指示還原表」單次還原（`rules.restore` 不變）。

證偽：`test_instruction_and_message_placeholders_disjoint`（探針 (d) 的兩段文字 ⇒ 兩表鍵集合交集為空，回答含兩個占位符時各自還原為對的原文）；`mask` 既有測試全綠（預設行為不變）。

### D6 附帶方式：供應商原生系統欄位

`dispatch(..., instructions: Attachment)`；`call_provider(..., system: str | None = None)`：OpenAI `responses.create(instructions=system)`、Anthropic `messages.create(system=system)`、Gemini `GenerateContentConfig(system_instruction=system)`；`system is None` 時三家都不帶該參數（與現況位元組相同）。本機 `OllamaClient.answer(message, model, system=None)` 在 `messages` 前插 `{"role":"system","content":system}`。會話路徑每輪以當下指示附帶，指示不寫入會話紀錄、不進上下文列（`select_context` 不變），輪次結果只存 `instructions_status`。

不採「拼進使用者訊息」：會改變訊息的位置座標（標示、標記、雜湊都以訊息碼位計），也讓雲端端無法分辨指示與內容。

證偽：轉接器假實作斷言三家各自的參數名與值；`system=None` 時呼叫參數與改前快照相同（`test_no_instruction_call_unchanged`）。依賴倉外行為的部分已由探針 (a) 核 SDK 簽名；真供應商是否遵循系統指示屬真棧實錄（tasks 4.1）。

### D7 本機回答也附帶，且不論指示等級

本機回答不出境，指示原文附帶（含 `HIGH_RISK` 指示與指示判定失敗）；理由：使用者期待指示處處生效，且 LOCAL 路由本來就收高危內容。`thinking` 等既有欄位不變。代價：本地上下文多至 1500 字，在 `num_ctx` 16384 內。屬取捨。

證偽：`test_local_answer_gets_instruction_even_if_high_risk`（假 Ollama 收到的 `messages[0]` 為 system 且等於原文，雲端 0 次）。

### D8 與提示注入防護的關係

1. 指示走完整判定鏈，**不設注入豁免**：規則層 R1～R13 與注入偵測器照跑，命中即 `HIGH_RISK`（不附帶雲端）。理由：指示以系統角色出境，權重高於訊息；豁免等於開一條「寫在設定頁就不查」的路。代價：探針中 12 筆有 2 筆合法指示被規則層擋（CI06、CI08），使用者在設定頁看到 `INJECTION` 標示後改寫。屬取捨。
2. **指示永不進判定器**：訊息的分類請求與注入偵測請求只由訊息（或會話合併文字）組成；指示的判定是另一次獨立的 `classify(text)`，兩者不共用 messages。指示的判定結果不改變訊息的等級、原因碼或路由。
3. 注入偵測器輸出的 `evidence` 照既有規則丟棄，不入日誌、不回 API。

證偽：`test_classifier_never_sees_instruction`（假 Ollama 記錄所有 `structured` 呼叫的 messages；送一則訊息時，除 PUT 階段外的任何分類請求都不含指示文字）；`test_instruction_verdict_does_not_change_message_level`（指示 HIGH_RISK、訊息 SAFE ⇒ 回應 `level=SAFE`、`route=CLOUD`）。

### D9 稽核與日誌

- 寫入：`instructions updated enabled=%s level=%s reason_code=%s categories=%s`；刪除：`instructions deleted`。
- 每則請求：既有一般行與覆寫行末尾加 `instructions=%s`（四值之一）。
- 不記：文字、字數、雜湊、標示位置、注入 `evidence`。422 照 N9／N15 不回顯輸入。

證偽：`test_instruction_never_logged`（caplog 全文不含指示任一 3 字以上子字串，含 PUT 失敗、判定失敗、雲端失敗三條路徑）。

### D10 長度上限 1500 字（碼位）

對齊 ChatGPT 單欄上限（訓練知識）；1500 遠小於分類分段 3000（`risk.py:40`），指示一定只成一段、判定只需一次模型呼叫對；也遠小於訊息上限 12000。空字串不允許（刪除走 `DELETE`）；只含空白者 422。

證偽：`test_length_limit`（1500 字 200、1501 字 422 且未寫入、未判定）。

### D11 介面

設定頁「自訂指示」區：多行文字框、`n／1500` 字數、啟用開關、儲存、刪除；儲存後顯示判定結果：SAFE「會附帶」、SENSITIVE「遮罩後附帶」並以既有黃色標示片段、HIGH_RISK「不會附帶到雲端（本機回答仍會使用）」並以紅色標示片段與原因（含「疑似提示注入」）。對話結果在 `WITHHELD` 顯示一行提示並連到設定頁；`APPLIED_MASKED` 顯示「自訂指示已遮罩後附帶」。不新增 localStorage 鍵；判定與標示只呈現 gateway 回傳欄位（ADR-0001 決策 2）。

證偽：`SettingsPage.test.tsx`（四種狀態文案、1501 字前端擋並顯示）、`ChatResult.test.tsx`（`WITHHELD` 提示）。

## Risks / Trade-offs

- [合法指示被注入規則誤判] → 設定頁即時顯示標示讓使用者改寫；誤判率以真棧實錄累積，屬 followup（規則層對系統提示文體的專屬評估集）。
- [降版即金鑰庫不可用] → 升版交易前把 `vault.db` 複製為同目錄 `vault.db.pre-v2`（`secure_file` 同權限，已存在則不覆蓋）；`docs/secure-storage-operations.md` 明寫降版步驟。
- [快取鍵漏欄位而放行舊判定] → 鍵含整個 `RuleSet`；分類模型或判定程式改變必經重啟（設定來自環境變數），重啟清空快取；D1 證偽測試守住。
- [雲端模型不遵循系統欄位] → 不影響安全，只影響品質；真棧實錄記錄。

## Migration Plan

1. 契約依 `contract-delta.md` 改（排在 override-three-choices 的 0.5.0 之後）。
2. 金鑰庫 migration 隨 gateway 啟動自動進行，升版前先留 `vault.db.pre-v2`；回滾＝停 gateway、以 `vault.db.pre-v2` 取代 `vault.db`、起舊版（升版後新增的金鑰與名單會遺失，文件明寫）。
