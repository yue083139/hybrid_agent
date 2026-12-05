# Design：人工審閱出境 v0.3

## Context

動機見 proposal.md「Why」。以下是現況中限制做法的幾點，行號錨以 `5e53ab4` 為準：

- 判定鏈是一條提早返回的序列：`services/gateway/src/hybrid_gateway/risk.py:44`「if any(s.type in {"API_KEY"」→ 注入 → 超長 → `risk.py:52`「semantic_signals(masked)」→ 逐塊模型。命中第一層就返回，後面各層沒有機會留下位置。
- 出境咽喉只有 `egress.py:71`「if target.provider == "ollama" or result.level == "HIGH_RISK"」這一個分岔；`SENSITIVE` 時送出 `egress.py:86`「message = decision.masked」。覆寫只要讓 `Decision` 在進咽喉前已重算為 `SAFE`／`SENSITIVE`，咽喉本身不用改。
- 會話路徑在 `conversation_context.py:66`「def blocked」把高危一律收成 `spans=[]`，再由 `api/conversations.py:155`「result.spans = prepared.current_spans」補回當則片段。歷史助手列取自 `conversation_context.py:44`「("assistant", turn.result.answer or "")」，內容是 `egress.py:100`「answer = restore(reply.text, decision.mapping)」在本機還原後的答案。
- 規則層憑證只認得片段：`rules.py:18` 私鑰規則只比對 `-----BEGIN … PRIVATE KEY-----` 標頭，`rules.py:20` 密碼規則以 `\S+` 只取第一個詞。現行行為下憑證一律整則高危，所以本體從未出境；一旦開放覆寫，就必須遮住整段（實測見 D3）。
- 金鑰庫 `vault.py` 的 `validate_existing` 要求資料表恰為 `[("api_keys",)]`，任何新表都會被當成竄改。
- 前端已有 `apps/web/src/ChatResult.tsx:3`「function MarkedText」以碼位標示 `spans`。
- 先例正文 `docs/discipline-precedents.md:37`「使用者可在介面上手動覆寫判定」要求這類行為走 S 檔提案，也就是本卡。

**業界對標**（知識時點 2026-06，未在本卡重新線上核對）：Microsoft Presidio 的 `AnalyzerEngine.analyze(allow_list=…)` 對應放行，`PatternRecognizer(deny_list=…)` 對應自訂辨識；LLM Guard 的 `Anonymize(hidden_names=…, allowed_names=…)` 對應遮罩名單與放行名單，`BanSubstrings` 對應不出境名單。NeMo Guardrails 以 rails 設定攔截，沒有逐則人工覆寫。三者都不提供「判定器故障後由人放行」，這一點是本產品定位（使用者保有出境權）的刻意偏離，由 ADR-0005 記錄。

## Goals / Non-Goals

**Goals:** 每個高危原因都有可見的位置或整則範圍；使用者能以標記與覆寫決定出境方式；名單是確定性、可稽核的「個人合規口徑」；紅色與規則層辨識到的憑證，在任何路徑（含覆寫）都不以原文出境。

**Non-Goals:** 調嚴分類門檻（卡 `stricter-classifier`）；以修正資料調整本地模型（卡 `personal-compliance-model`）；正規表達式規則；多使用者或依會話分開的名單；規則層認不得的憑證形狀（覆寫時無從遮罩，對話框明示）。

## Decisions

### D1 判定拆成「確定性前處理」與「判定」兩段，前處理全算完才定原因碼

`prepare_exposure(text, rules, marks) -> Exposure`（純函式，不呼叫模型）：

1. 名單快照讀不出時，標記 `rules_unavailable`，以整則為 `BLOCK` 標示（`source=RULES`），並以空名單繼續算其餘集合，讓標示仍然完整。
2. 在原文上算出：憑證片段（`API_KEY`／`PASSWORD`）、規則層其餘片段、紅色集合（`deny` 命中與 `BLOCK` 標記）、黃色集合（`mask` 命中與 `MASK` 標記）、放行集合（`allow` 命中與 `ALLOW` 標記）。
3. 解衝突的優先序為：紅色 > 憑證 > 黃色 > 放行。被放行完全覆蓋的非憑證規則片段丟棄；與紅色或憑證重疊的放行一律丟棄。
4. 組出偵測文字：放行範圍換成 `〔放行_n〕`；規則片段、黃色、紅色、憑證都換成 `〔遮罩_n〕`（沿用 `rules.mask`）。同時建立偵測文字碼位到原文碼位的對照，用來回推語意錨點、注入命中與模型塊的位置。
5. 在偵測文字上跑注入特徵規則（逐碼位正規化，帶位置）與語意規則（回錨點位置）。
6. `highlights`：BLOCK 項（憑證、紅色、注入、語意）、MASK 項（實際遮罩的片段）、ALLOW 項。

`classify(text, client, action, *, rules, marks)` 先跑 `prepare_exposure`，再依合併表定原因碼：`RULES_UNAVAILABLE` → `CREDENTIAL` → `USER_BLOCK` → `PROMPT_INJECTION` → `INPUT_TOO_LONG` → `SEMANTIC_RULE` → 逐塊模型與偵測器。只有前面全部沒命中才呼叫 Ollama；模型判高危的那一塊回推成原文範圍，追加為 `MODEL_CHUNK` 標示。憑證排在 `USER_BLOCK` 之前，所以兩者同時命中時原因碼是 `CREDENTIAL`、類別含 `CREDENTIAL`，覆寫一定要輸入確認詞。

**替代方案**：保留提早返回，被擋時再補算一次位置。缺點是要維護兩套路徑，而且補算時遺漏的層不會被測到，所以不採用。
**證偽欄**：可證偽。`tests/test_block_review.py::test_highlights_cover_every_deterministic_hit` 送入同時含金鑰與合約條款的合成文字，斷言原因碼為 `CREDENTIAL`，且 `RULE` 與 `SEMANTIC` 兩種 `source` 都在（實作輪附 pytest 原樣輸出）。

### D2 人工覆寫：無狀態、綁內容雜湊、唯一的 `apply_override`

`override = {content_sha256, acknowledged_reason, acknowledged_categories, credential_phrase?}`，其中 `content_sha256` 是前端對「畫面上看到的訊息＋標記」算出的 SHA-256。正規形式為 `message` 的 UTF-8，接一個 `\n`，再接 `marks` 依 `(start, end, action)` 排序後的 JSON 陣列：每項鍵序固定為 `start`、`end`、`action`，分隔符為 `,` 與 `:`、不含空白，非 ASCII 不跳脫。前後端各有一組固定測試向量，兩邊以同一向量斷言相同雜湊。

`risk.apply_override(decision, exposures, override, target)` 是唯一的覆寫入口。`/v1/chat` 直接呼叫它，會話路徑則在 `prepare_context` 合併各列與整體結果**之後**呼叫，核對的是使用者實際看到的合併結果：

- 合併結果不是 `HIGH_RISK`：忽略覆寫，照常路由。
- 合併結果是 `HIGH_RISK`：依序核對，任一項不符就拒絕，雲端零呼叫。
  - 目標為雲端，否則回 422。
  - 伺服器重算的雜湊等於 `content_sha256`，否則回 409 `OVERRIDE_STALE`。
  - 原因碼等於 `acknowledged_reason`，類別為 `acknowledged_categories` 的子集，否則回 409 `OVERRIDE_STALE`。
    - 例外（實作輪回稿）：高危走本地且本地回答失敗時，`egress` 把回應原因碼改寫為 `LOCAL_UNAVAILABLE`，使用者只看得到它，因此高危路由為 `LOCAL` 時 `acknowledged_reason=LOCAL_UNAVAILABLE` 也視為相符（`BLOCK` 模式不會改寫，不收別名）；雜湊與類別照樣嚴格核對。名單無法讀取的警示不靠原因碼，前端改看 `source=RULES` 的標示。
    - 目標為本地模型的覆寫由請求模型先以驗證錯誤 422 擋下；`check_override` 內的同條件只是縱深防禦，回 409 `OVERRIDE_STALE`。
  - 類別含 `CREDENTIAL` 時，`credential_phrase` 須恰為「我確認送出憑證」，否則回 422 `OVERRIDE_CONFIRMATION_REQUIRED`。
- 全部成立時，以確定性重算產出新的 `Decision`：遮罩集合＝憑證＋規則片段＋黃色＋**紅色**，扣掉放行（憑證與紅色不可扣）。有遮罩片段時等級為 `SENSITIVE`，否則為 `SAFE`；原因碼 `USER_OVERRIDE`；類別保留原判定。
- 重算過程拋出任何例外都回 `HIGH_RISK`，原因碼沿用原判定，雲端零呼叫。

紅色併入遮罩集合，是為了同時成立負責人的兩項裁定：「全部可覆寫」與「紅色不出境」。覆寫讓訊息出境，但紅色片段只以占位符出境。如果紅色來自「定位不到、整則標紅」的後備（D5），覆寫後整則都是占位符；這時對話框要明示「整則將以遮罩送出」。

**替代方案**：伺服器發一次性 token。缺點是要維護記憶體狀態，重啟就失效。內容雜湊已能把確認綁到這一則的內容與標記；會話路徑的歷史部分則由 `expected_revision` 綁定。所以不採用 token。
**證偽欄**：可證偽。`test_override_stale_zero_egress`：雜湊對、原因對，但重判多出 `CONTRACT`，斷言回 409 且假轉接器呼叫次數為 0。`test_override_hash_mismatch_zero_egress`：判定器停機時，以 A 訊息的覆寫送 B 訊息，斷言回 409 且呼叫次數為 0。`test_override_masks_red`：`deny` 含「鳳凰計畫」並覆寫，斷言送出的文字不含「鳳凰計畫」。`test_override_recompute_exception_zero_egress`：讓重算拋例外，斷言呼叫次數為 0。

### D3 憑證：規則層改成遮住整段，覆寫要加確認詞

- 私鑰規則改為從 `-----BEGIN … PRIVATE KEY-----` 比對到對應的 `-----END … PRIVATE KEY-----`（跨行、非貪婪）；找不到 `END` 時遮到全文結尾。
- 密碼規則改為從關鍵字遮到行尾。
- 確認詞固定為「我確認送出憑證」，前端要求逐字輸入，gateway 逐字核對。
- 覆寫時遮罩集合永遠含憑證片段，放行不能扣。規則層認不得的憑證形狀無從遮罩，對話框固定顯示「系統只能遮住它認得的憑證格式」。

現況實測（`5e53ab4`，合成私鑰與密碼）：

```
[Span(start=0, end=31, type='API_KEY'), Span(start=107, end=120, type='PASSWORD')]
'〔遮罩_1〕\nMIIEAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA\n-----END RSA PRIVATE KEY-----\n〔遮罩_2〕 def ghi'
```

私鑰本體與密碼的後兩段都留在原文。

**證偽欄**：可證偽。`test_credential_override_masks_key`（`sk-` 後接 40 個 `0`）、`test_private_key_body_masked`（上述合成私鑰覆寫後送出，斷言不含 `MIIE`）、`test_password_masked_to_line_end`（斷言不含 `def ghi`）。

### D4 名單存入金鑰庫 `vault.db` 的新表 `exposure_rules`

- 結構：`exposure_rules(id TEXT PRIMARY KEY, list TEXT NOT NULL, ciphertext BLOB NOT NULL, created_at TEXT NOT NULL)`。規則文字以金鑰庫主密鑰 Fernet 加密，`list` 為 `allow|mask|deny`。
- 版本標記：建表時同一交易內設 `PRAGMA user_version = 1`。`validate_existing` 接受兩種狀態：`user_version=0` 且只有 `api_keys`（舊庫，啟動時在同一交易建表並升版），或 `user_version=1` 且恰為 `api_keys` 與 `exposure_rules`，兩表結構都要逐欄核對。其他狀態一律 `VaultUnavailable`。
- 讀取：每次判定在同一連線讀出並解密全部規則（上限 500 條）；任一列解密或格式不符就 `RULES_UNAVAILABLE`。
- 金鑰庫狀態分三種（沿用 secure-key-persistence「明確區分未初始化、不可存取」）：
  - 未初始化（`vault.db` 不存在）：名單視為空，判定照常。此時雲端拿不到 API 金鑰，`egress.dispatch` 會回 `VAULT_UNAVAILABLE` 或 `KEY_NOT_CONFIGURED`，不存在出境路徑；只用 Ollama 的使用者行為不變。
  - 庫存在但不可用（`vault.db` 存在而 `app.state.vault is None`，或任一名單列解密、格式不符）：判定回 `RULES_UNAVAILABLE`。
  - 可用：正常讀名單。
- 「既有資料」的判斷：`storage_ops` 決定能否生成新主密鑰時（現行只數 `api_keys`），改為 `api_keys` 與 `exposure_rules` 任一有列即算有資料，有資料而主密鑰缺失時拒絕初始化；`validate_existing` 也要逐列解密名單，任一列失敗即 `VaultUnavailable`。`storage_ops` 呼叫 `validate_existing` 的各處（初始化、移轉、驗證）因此一併涵蓋名單。
- 寫入沿用 `Vault.connect()`（`PRAGMA synchronous=FULL`），在交易提交後才回成功。

**為何不用獨立加密檔**（v0.1 的做法）：獨立檔被刪除時，分不出是「從未建立」還是「遺失」，只能當成空名單，等於不出境名單在使用者不知情下被清空（紅隊提案輪發現）。放進 `vault.db` 之後，刪除名單就等於刪除金鑰庫，API 金鑰會一起消失，使用者必然察覺；只刪表需要直接改 SQLite，屬於同一 OS 使用者的蓄意竄改，落在 ADR-0004 已接受的信任邊界內，而且 `user_version` 會讓這種竄改被判為 `VaultUnavailable`。
**代價**：這是一條 SQLite 結構變更（S 檔、須負責人批准），也推翻了 ADR-0004「無 SQLite schema 變更」的範圍陳述，ADR-0005 會記錄。
**證偽欄**：可證偽。`test_rules_row_corrupt_fails_closed`：竄改一列密文，斷言回 `RULES_UNAVAILABLE` 且假轉接器呼叫次數為 0。`test_uninitialized_vault_rules_empty`：`vault.db` 不存在時，一般文字判 `SAFE`。`test_init_refuses_when_only_rules_exist`：庫裡只有名單、主密鑰缺失時，初始化拒絕且不生成新主密鑰。`test_vault_dropped_rules_table_unavailable`：`user_version=1` 但缺表時，斷言 `VaultUnavailable`。`test_legacy_vault_upgrades`：舊庫只有 `api_keys`，啟動後兩表都在、金鑰仍可解密。

### D5 比對口徑：放行嚴格、遮罩與不出境寬鬆、命中次數不符就整則不出境

- `allow`：字面量、區分大小寫、完全比對。放行會擴大出境面，比對刻意從嚴。
- `mask`／`deny`：以「基字＋後隨組合字元」為一組，先剝除格式字元（Cf）與變體選擇符（U+FE00～FE0F、U+E0100～E01EF），再做 NFKC 與 casefold，然後以字面量比對，命中位置回推原文碼位。
- 兜底：對整串做同樣的剝除、正規化與 casefold 後計算命中次數，若不等於定位到的次數，判 `USER_BLOCK` 並以整則標紅。

**證偽欄**：可證偽，已跑探針。`python -I -X utf8 probes/rule_match_normalization_probe.py`，原樣輸出摘要（全文見 `probes/results/rule-match-normalization.json`）：

```
全形英數 [[4, 10], [11, 17]] whole 2 fallback False
大小寫 [[0, 14], [17, 31]] whole 2 fallback False
ß 展開 [[0, 6]] whole 1 fallback False
合字 ﬁ [[0, 6]] whole 1 fallback False
預組與分解並存 [[0, 5], [8, 12]] whole 2 fallback False
只有分解 [[3, 8]] whole 1 fallback False
零寬空白切開 [[0, 5]] whole 1 fallback False
軟連字號切開 [[0, 7]] whole 1 fallback False
異體字選擇符 [[0, 5]] whole 1 fallback False
中文不變 [[4, 7]] whole 1 fallback False
```

v0.1 的逐碼位比對在「預組與分解並存」只定位到一處，「零寬空白、軟連字號、異體字選擇符」三列則完全漏掉（紅隊實測 `[] False False`）。v0.2 改以組為單位、剝除可忽略字元之後，十列都完整定位，兜底沒有觸發。兜底屬於縱深防禦，探針裡沒有觸發它的自然樣本，所以由單元測試注入「整串命中次數大於定位次數」來證明會紅。

### D6 逐則標記、覆寫與名單的 API 形狀（契約差異）

`contracts/openapi.yaml` 的變更全部是新增欄位或新增列舉值：

- `Mark {start, end, action: MASK|BLOCK|ALLOW}`：`ChatRequest.marks`、`ConversationChat.marks`、`ConversationTurn.marks` 皆為選填，最多 200 項。
- `Override {content_sha256, acknowledged_reason, acknowledged_categories, credential_phrase?}`：`ChatRequest.override` 與 `ConversationChat.override` 皆為選填，不保存。
- `Highlight {start, end, kind: BLOCK|MASK|ALLOW, source: RULE|SEMANTIC|INJECTION|DENY_LIST|MASK_LIST|ALLOW_LIST|USER_MARK|MODEL_CHUNK|RULES|HISTORY}`：`ClassifyResponse.highlights` 為必填，預設 `[]`；`ChatResponse` 透過繼承取得。
- `ReasonCode` 新增 `USER_BLOCK`、`RULES_UNAVAILABLE`、`USER_OVERRIDE`；`Span.type` 新增 `USER_MASK`、`USER_BLOCK`（覆寫時紅色以此類型遮罩）。
- 錯誤碼新增 409 `OVERRIDE_STALE`、422 `OVERRIDE_CONFIRMATION_REQUIRED`、503 `RULES_UNAVAILABLE`、404 `RULE_NOT_FOUND`、409 `RULE_DUPLICATE`。
- 新端點 `/v1/rules`（GET、POST）與 `/v1/rules/{rule_id}`（DELETE）；schema 為 `Rule {id, list, text, created_at}`、`RuleCreate {list, text}`、`RuleList {rules}`。
- 冪等：`history.reserve` 比對既有輪次時，除了 `message`、`target`，還要比對 `marks`，不同就回 `REQUEST_CONFLICT`。覆寫重送**必須使用新的 `request_id`**；沿用舊 `request_id` 只會拿回原本被擋的輪次（既有冪等語意），前端負責產生新的 id。

**證偽欄**：可證偽。`ops/tests/test_contract_schema.py` 與 `services/gateway/tests/test_conversation_api.py` 既有的契約比對會以新 schema 驗證回應；新增欄位卻沒更新契約時會判紅。

### D7 會話路徑

- 每一列都跑 `prepare_exposure` 與 `classify`：當則帶本次的 `marks`；歷史使用者列帶該輪保存的 `marks`。
- **標記的字面值會傳播**：本會話**全部已完成輪次**（不限於進入上下文的最近 8 輪，會話上限 100 輪）**與當則**的 `MASK` 與 `BLOCK` 標記，取其原文字面值，當成該次上下文的臨時遮罩名單與臨時不出境名單，套用到上下文的**每一列**，包括助手列。標記所在的輪次滑出上下文窗口之後，傳播仍然有效。這樣一來，雲端回答引用占位符、在本機還原成原文並存進歷史之後，下一輪仍然會被遮住或擋下。`ALLOW` 標記不傳播，只作用於原列的原範圍。當則也納入，是因為當則標黃的字詞可能早已出現在先前的助手回答裡（實作輪回稿）。整體 JSON 判定另把各列的 `ALLOW` 標記投影成 JSON 碼位的放行標記，否則整體判定會再次命中使用者已放行的片段。
- 整體 JSON 判定時，把各列的遮罩集合投影到 JSON 碼位上（沿用既有 `boundaries` 投影）。
- 合併後才呼叫 `apply_override`（D2）。有效覆寫時，先把路由為 `LOCAL` 或 `BLOCK` 的歷史輪次（從未出境過）整輪移出上下文，再對剩下的每一列與整體改走確定性重算，遮罩合併邏輯不變。覆寫只放行使用者確認的這一則，不會連帶放行先前被擋的輪次與它們的本地回答；確認畫面顯示「先前未出境的 N 輪不會一起送出」。
- `Prepared` 新增 `current_highlights`（當則的標示，以當則原文碼位表示），`api/conversations.py` 比照 `current_spans` 寫回。判高危時 `blocked()` 也保留它。若高危來自歷史列，追加一筆整則範圍、`source=HISTORY` 的 BLOCK 標示，前端據此顯示「高危來自先前輪次」。
- 覆寫不隨輪次保存。下一輪若因歷史再度判高危，要重新確認。

**證偽欄**：
- 標記傳播可證偽：`test_masked_value_quoted_by_cloud_answer_not_resent`。第一輪標黃「王小明」，假雲端回答引用占位符；第二輪斷言假轉接器收到的上下文不含「王小明」。`test_masked_value_propagates_beyond_window`：同樣情境推到第 10 輪（第 1 輪已滑出窗口），斷言仍不含「王小明」。
- 覆寫排除未出境輪次可證偽：`test_override_excludes_local_turns`。第一輪判高危走本地，第二輪覆寫，斷言假轉接器收到的上下文不含第一輪的訊息與本地回答。
- 覆寫不保存屬取捨：每輪重新確認會增加摩擦，換來的是「整體 JSON 判定」這道跨輪組合防線不被永久關閉；摩擦可以靠把片段存成放行規則消除，這也是產品要的回饋迴路。

### D8 前端互動

- 結果卡片：`MarkedText` 改為依 `highlights` 上色，紅底代表 BLOCK、黃底代表 MASK、綠色底線代表 ALLOW。
- 高危時顯示「仍要送出」，按下後打開頁內對話框（不使用 `window.confirm`），列出原因、類別，以及會以遮罩送出的片段數。三種情況有固定文案：
  - 原因為 `RULES_UNAVAILABLE`：「名單無法讀取，這次不會套用你的遮罩與不出境名單」。
  - 類別含 `CREDENTIAL`：要求逐字輸入確認詞，並顯示「系統只能遮住它認得的憑證格式」。
  - 紅色為整則：「整則將以遮罩送出」。
- 前端以 Web Crypto（`crypto.subtle.digest`）計算 `content_sha256`，並為覆寫重送產生新的 `request_id`。
- 標記：在訊息預覽（送出前）或結果卡片的原文上選取文字，浮出工具列「遮罩／不出境／放行／清除」；也可以點系統的紅標或黃標直接改色。改完按「依標記重新送出」。
- 回饋迴路：每次改色或覆寫成功後，該片段旁顯示「存成規則」（對應三種名單）。設定頁新增「出境名單」區，可列出、新增與刪除。
- 前端不做任何判定，只送標記與確認內容（ADR-0001 決策 2）。

**證偽欄**：可證偽。`apps/web/src/BlockReview.test.tsx` 斷言：紅黃上色；「仍要送出」送出的 `override` 等於畫面上的原因、類別與雜湊；覆寫重送使用新的 `request_id`；憑證類未輸入確認詞時按鈕停用；`RULES_UNAVAILABLE` 對話框含固定文案。

## Risks / Trade-offs

- [使用者以覆寫或放行送出真正的機密] → 這是負責人裁定的產品定位，以二次確認、內容雜湊、憑證確認詞與稽核日誌緩解；紅色與規則層認得的憑證在任何路徑都只以占位符出境。
- [規則層認不得的憑證形狀，覆寫後以原文出境] → 對話框固定明示；擴充憑證形狀列入 followup。
- [放行片段送入模型時換成占位符，可能改變模型對整句的判斷] → 實作輪以 `make gate-eval` 實錄讀數；評估集不含名單，讀數應不變，若變動即為實作錯誤。
- [`vault.db` 不可用時每則都被擋，名單也無法編輯] → 與 API 金鑰共命運；此時雲端本來就無法使用，介面沿用既有 `VAULT_UNAVAILABLE` 提示。
- [標記位置與前端顯示不一致（UTF-16 與碼位）] → 沿用契約 N12，一律以碼位計算，前端用 `Array.from`；雜湊以 UTF-8 計算，與碼位無關。

## Migration Plan

- 首次以新版啟動時，`Vault.__init__` 在同一交易內建立 `exposure_rules` 並設 `user_version=1`；名單為空時，判定行為與現在相同。
- 舊會話輪次沒有 `marks` 與 `highlights` 欄位，讀取時預設為 `[]`。
- 回滾風險有兩項：
  - 舊版 `validate_existing` 要求資料表恰為 `api_keys`，遇到新表會判 `VaultUnavailable`，結果是雲端完全不可用（fail-closed，不會外洩）。
  - 舊版 `StrictModel` 拒絕未知欄位，存了 `marks` 或 `highlights` 的會話輪次會判 `HISTORY_CORRUPT`。
- 回滾步驟（寫進 PR 回滾段）：先以 `GET /v1/rules` 匯出名單 → 備份 `vault.db` → `DROP TABLE exposure_rules; PRAGMA user_version=0;` → 備份並清除會話資料 → 退版。回滾後再升版時，新版會把它當成舊庫建空表，名單必須手動匯回；PR 回滾段明示「回滾會清空名單」。
