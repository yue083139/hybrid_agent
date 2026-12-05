# Design：人工審閱出境 v0.1

## Context

動機見 proposal.md「Why」。以下是現況中限制做法的幾點，行號錨以 `5e53ab4` 為準：

- 判定鏈是一條提早返回的序列：`services/gateway/src/hybrid_gateway/risk.py:44`「if any(s.type in {"API_KEY"」→ 注入 → 超長 → `risk.py:52`「semantic_signals(masked)」→ 逐塊模型。命中第一層就返回，後面各層沒有機會留下位置。
- 出境咽喉只有 `egress.py:71`「if target.provider == "ollama" or result.level == "HIGH_RISK"」這一個分岔；`SENSITIVE` 時送出 `egress.py:86`「message = decision.masked」。覆寫只要讓 `Decision` 在進咽喉前已重算為 `SAFE`／`SENSITIVE`，咽喉本身不用改。
- 會話路徑在 `conversation_context.py:66`「def blocked」把高危一律收成 `spans=[]`，再由 `api/conversations.py:155`「result.spans = prepared.current_spans」補回當則片段。
- 前端已有 `apps/web/src/ChatResult.tsx:3`「function MarkedText」以碼位標示 `spans`。
- 先例正文 `docs/discipline-precedents.md:37`「使用者可在介面上手動覆寫判定」要求這類行為走 S 檔提案，也就是本卡。

**業界對標**（知識時點 2026-06，未在本卡重新線上核對）：Microsoft Presidio 的 `AnalyzerEngine.analyze(allow_list=…)` 對應放行，`PatternRecognizer(deny_list=…)` 對應自訂辨識；LLM Guard 的 `Anonymize(hidden_names=…, allowed_names=…)` 對應遮罩名單與放行名單，`BanSubstrings` 對應不出境名單。NeMo Guardrails 以 rails 設定攔截，沒有逐則人工覆寫。三者都不提供「判定器故障後由人放行」，這一點是本產品定位（使用者保有出境權）的刻意偏離，由 ADR-0005 記錄。

## Goals / Non-Goals

**Goals:** 每個高危原因都有可見的位置或整則範圍；使用者能以標記與覆寫決定出境方式；名單是確定性、可稽核的「個人合規口徑」。

**Non-Goals:** 調嚴分類門檻（卡 `stricter-classifier`）；以修正資料調整本地模型（卡 `personal-compliance-model`）；正規表達式規則；多使用者或依會話分開的名單。

## Decisions

### D1 判定改為「先全算確定性層，再依合併表定原因碼」

`classify(text, client, action, *, rules, marks, override)` 的步驟：

1. 載入名單快照。名單檔存在但讀不出時，回 `RULES_UNAVAILABLE`，並以整則為 `BLOCK` 標示。
2. 在原文上算出以下各集合：憑證片段（`API_KEY`／`PASSWORD`）、規則層其餘片段、`deny` 命中與 `BLOCK` 標記、`mask` 命中與 `MASK` 標記、`allow` 命中與 `ALLOW` 標記。
3. 解衝突，優先序為 deny／BLOCK > 憑證 > MASK > ALLOW。被 ALLOW 完全覆蓋的非憑證規則片段要丟棄；與 BLOCK 重疊的 ALLOW 或 MASK 也丟棄。
4. 組出偵測文字：ALLOW 範圍換成 `〔放行_n〕`，規則片段與 MASK 範圍換成 `〔遮罩_n〕`（沿用 `rules.mask`）。同時建立偵測文字碼位到原文碼位的對照，用來回推語意錨點與模型塊的位置。
5. 在偵測文字上跑注入特徵規則（逐碼位正規化，帶位置）與語意規則（回錨點位置）。
6. 合併表依 spec 的順序決定原因碼。只有在需要模型層時才呼叫 Ollama；模型判高危的那一塊回推成原文範圍，作為 `MODEL_CHUNK` 標示。
7. `highlights` 由步驟 2～6 的結果組成：BLOCK 項（憑證、deny／紅標、注入、語意、模型塊）、MASK 項（實際遮罩的片段）、ALLOW 項。

**替代方案**：保留提早返回，被擋時再補算一次位置。缺點是要維護兩套路徑，而且補算時遺漏的層不會被測到，所以不採用。
**證偽欄**：可證偽。`tests/test_block_review.py::test_highlights_cover_every_deterministic_hit` 送入同時含金鑰與合約條款的合成文字，斷言兩種 `source` 都在（實作輪附 pytest 原樣輸出）。

### D2 人工覆寫是「無狀態、重新判定、核對確認內容」

`override = {acknowledged_reason, acknowledged_categories, credential_phrase?}`。gateway 照常完整判定一次：

- 結果不是 `HIGH_RISK`：忽略覆寫，照常路由。
- 結果是 `HIGH_RISK`：核對原因碼相等、類別為子集、目標為雲端，類別含 `CREDENTIAL` 時另核對確認詞。全部成立時以「確定性重算」產出新的 `Decision`：遮罩集合＝憑證片段＋其餘規則片段＋MASK，扣掉 ALLOW（憑證不可扣）；有遮罩片段時等級為 `SENSITIVE`，否則為 `SAFE`；原因碼 `USER_OVERRIDE`；類別保留原判定。

**替代方案**：伺服器發一次性 token，綁定訊息雜湊。缺點是要維護記憶體狀態，重啟或冪等重送就失效；而且 token 與確認同樣由本機前端取得，沒有多擋住什麼。核對「使用者看過的原因與類別」已能保證使用者確認的就是這一次的判定，所以不採用。
**證偽欄**：可證偽。`test_override_stale_zero_egress`：先以類別 `[]` 確認，再讓重判回 `CONTRACT`，斷言回 409 且假轉接器呼叫次數為 0。`test_override_after_classifier_timeout`：斷言呼叫次數為 1 且送出的文字不含 email 原文。

### D3 憑證覆寫：只遮罩出境，加確認詞

確認詞固定為「我確認送出憑證」，前端逐字輸入，gateway 逐字核對。覆寫路徑的遮罩集合永遠含憑證片段，ALLOW 不能扣掉，因此任何路徑都不會讓憑證原文出境。
**證偽欄**：可證偽。`test_credential_override_masks_key`：送入 `sk-` 後接 40 個 `0`，以有效覆寫送出，斷言假轉接器收到的文字不含該字串。

### D4 三種名單存成金鑰庫主密鑰加密的單一檔

- 路徑：`storage_paths.root / "exposure-rules.enc"`。內容是 Fernet（金鑰庫主密鑰）加密的 JSON：`{"version":1,"rules":[{id,list,text,created_at}]}`。
- 寫入：取得檔案鎖 → 寫暫存檔、fsync → `os.replace` → fsync 目錄，沿用 `storage_paths.secure_file` 的權限處理。
- 讀取：每次判定讀一次快照，以 `(mtime_ns, size)` 快取解密結果。
- 檔案不存在時，名單視為空，判定照常。檔案存在但金鑰庫不可用、解密失敗或 JSON 不符時，判定一律回 `RULES_UNAVAILABLE`。

**為何不放進 `vault.db` 新表**：`vault.py` 的 `CREATE TABLE` 屬資料庫結構變更，會多一條 migration 線；名單資料量小、沒有查詢需求，單檔原子替換就足夠。
**為何用金鑰庫主密鑰而非會話主密鑰**：名單屬設定類機密，和 API 金鑰同一個保管邊界；會話主密鑰只管歷史內容。
**證偽欄**：可證偽。`test_rules_file_corrupt_fails_closed`：寫入亂碼後送請求，斷言回 `RULES_UNAVAILABLE` 且假轉接器呼叫次數為 0。

### D5 比對口徑：放行嚴格、遮罩與不出境寬鬆

- `allow`：字面量、區分大小寫、完全比對。放行會擴大出境面，比對刻意從嚴。
- `mask`／`deny`：逐碼位 NFKC 正規化後 casefold，再以字面量比對，命中位置回推原文碼位。
- 若整串正規化後命中、逐碼位卻定位不到，判為 `USER_BLOCK` 並以整則標紅。

**證偽欄**：可證偽，已跑探針。`python -I -X utf8 probes/rule_match_normalization_probe.py`，原樣輸出摘要（全文見 `probes/results/rule-match-normalization.json`）：

```
全形英數 [[4, 10], [11, 17]] ['ＰＲＯＪ－Ａ', 'proj-a'] True
大小寫 [[0, 14], [17, 31]] ['Project Falcon', 'project falcon'] True
ß 展開 [[0, 6]] ['Straße'] True
合字 ﬁ [[0, 6]] ['ﬁnance'] True
組合附加符號 [[8, 12]] ['café'] False
中文不變 [[4, 7]] ['甲乙丙'] True
```

「組合附加符號」一列只命中預組字的 `café`，漏掉 `cafe` 加 U+0301 的寫法，而且整串與逐碼位結果不一致（False）。這就是需要「定位不到即整則標紅」後備的證據。

### D6 逐則標記與覆寫的 API 形狀（契約差異）

`contracts/openapi.yaml` 的變更全部是新增欄位或新增列舉值：

- `Mark {start, end, action: MASK|BLOCK|ALLOW}`：`ChatRequest.marks`、`ConversationChat.marks`、`ConversationTurn.marks` 皆為選填，最多 200 項。
- `Override {acknowledged_reason, acknowledged_categories, credential_phrase?}`：`ChatRequest.override` 與 `ConversationChat.override` 皆為選填。
- `Highlight {start, end, kind: BLOCK|MASK|ALLOW, source: RULE|SEMANTIC|INJECTION|DENY_LIST|MASK_LIST|ALLOW_LIST|USER_MARK|MODEL_CHUNK|RULES}`：`ClassifyResponse.highlights` 為必填，預設 `[]`；`ChatResponse` 透過繼承取得。
- `ReasonCode` 新增 `USER_BLOCK`、`RULES_UNAVAILABLE`、`USER_OVERRIDE`；`Span.type` 新增 `USER_MASK`。
- 錯誤碼新增 409 `OVERRIDE_STALE`、422 `OVERRIDE_CONFIRMATION_REQUIRED`、503 `RULES_UNAVAILABLE`、404 `RULE_NOT_FOUND`、409 `RULE_DUPLICATE`。
- 新端點 `/v1/rules`（GET、POST）與 `/v1/rules/{rule_id}`（DELETE）；schema 為 `Rule {id, list, text, created_at}`、`RuleCreate {list, text}`、`RuleList {rules}`。
- 冪等：`history.reserve` 比對既有輪次時，除了 `message`、`target`，還要比對 `marks` 與 `override`，不同就回 `REQUEST_CONFLICT`。

**證偽欄**：可證偽。`ops/tests/test_contract_schema.py` 與 `services/gateway/tests/test_conversation_api.py` 既有的契約比對會以新 schema 驗證回應；新增欄位卻沒更新契約時會判紅。

### D7 會話路徑

`prepare_context` 對每一列都呼叫新版 `classify`：當則帶 `marks` 與 `override`，歷史使用者列帶該輪保存的 `marks`，助手列不帶標記；整體 JSON 判定時，把各列標記投影到 JSON 碼位上（沿用既有 `boundaries` 投影）。

- 有效覆寫時，每一列與整體都改走確定性重算，遮罩合併邏輯不變。
- 判高危時，`blocked()` 改為保留當則的 `highlights`；如果高危來自歷史列，當則的 `highlights` 可能為空，前端顯示「高危來自先前輪次」。
- 覆寫不隨輪次保存。下一輪若因歷史再度判高危，要重新確認。

**證偽欄**：屬取捨。每輪重新確認會增加摩擦，換來的是「整體 JSON 判定」這道跨輪組合防線不被永久關閉。摩擦可以靠把片段存成放行規則消除，這也是產品要的回饋迴路。

### D8 前端互動

- 結果卡片：`MarkedText` 改為依 `highlights` 上色，紅底代表 BLOCK、黃底代表 MASK、綠色底線代表 ALLOW。高危時顯示「仍要送出」，憑證類另出確認詞輸入框。對話框是頁內元件，不使用 `window.confirm`。
- 標記：在訊息預覽（送出前）或結果卡片的原文上選取文字，浮出工具列「遮罩／不出境／放行／清除」。也可以點系統的紅標或黃標直接改色。改完按「依標記重新送出」。
- 回饋迴路：每次改色或覆寫成功後，該片段旁顯示「存成規則」（對應三種名單）。設定頁新增「出境名單」區，可列出、新增與刪除。
- 前端不做任何判定，只送標記與確認內容（ADR-0001 決策 2）。

**證偽欄**：可證偽。`apps/web/src/BlockReview.test.tsx` 斷言：紅黃上色；「仍要送出」送出的 `override` 等於畫面上顯示的原因與類別；憑證類未輸入確認詞時按鈕停用。

## Risks / Trade-offs

- [使用者以覆寫或放行送出真正的機密] → 這是負責人裁定的產品定位，以二次確認、憑證確認詞與稽核日誌緩解；憑證原文沒有出境路徑。
- [放行片段送入模型時換成占位符，可能改變模型對整句的判斷] → 實作輪以 `make gate-eval` 實錄讀數；評估集不含名單，讀數應不變，若變動即為實作錯誤。
- [名單檔損壞會讓每則都被擋] → 刻意 fail-closed；介面顯示 `RULES_UNAVAILABLE` 並提示刪除或還原名單檔，且仍可用覆寫送出。
- [逐碼位正規化漏掉組合字元] → D5 後備會整則標紅（探針已證）。
- [標記位置與前端顯示不一致（UTF-16 與碼位）] → 沿用契約 N12，一律以碼位計算，前端用 `Array.from`。

## Migration Plan

純新增：沒有名單檔時行為與現在相同（`highlights` 是新欄位）。舊的會話輪次沒有 `marks` 與 `highlights` 欄位，讀取時預設為 `[]`。回滾時要注意：舊版的 `StrictModel` 會拒絕未知欄位，所以已存了 `marks` 或 `highlights` 的輪次，舊版讀到會判 `HISTORY_CORRUPT`。回滾步驟是先備份並刪除會話資料（或確認沒有新欄位），再刪除名單檔並退版。這一點寫進 PR 的回滾段。
