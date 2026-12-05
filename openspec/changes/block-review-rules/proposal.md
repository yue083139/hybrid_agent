# 人工審閱出境：紅黃標示、人工覆寫與三種自訂名單

版本：v0.1
檔位：S（風險分級口徑、出境路徑、`contracts/` 變更、修訂 ADR-0002 與基本紀律「預設不出境」）；主人：@yue083139；狀態：提案定稿待評審。
評審閉環否：未派（待紅隊＋架構雙通道提案輪）；測試與門禁綠否：探針 `probes/rule_match_normalization_probe.py` 已跑，產品驗收未跑。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-087～M-093，皆 uncovered；不改既有行的覆蓋聲明。

1. 選「人工覆寫可推翻任何高危原因（含判定器故障與憑證）」，憑證另須輸入確認詞，覆寫時遮罩照套／代價：基本紀律 3 由「任何故障不出境」收窄為「無有效人工覆寫時故障不出境」，ADR-0002 決策 3、4 被修訂／可被「未附覆寫或覆寫不符時，任一判定器故障下雲端轉接器呼叫次數不為 0」證偽。
2. 選三種名單＋逐則標記：放行（白）、遮罩（黃）、不出境（紅）；紅色一律讓整則不出境，紅色優先於一切／代價：使用者標錯的紅色只能自己取消，否則該則一律走本地／可被「同一片段同時命中紅與白或黃時，雲端轉接器被呼叫」證偽。
3. 選放行為片段級：放行片段不送任何偵測層，其餘文字照跑全鏈；憑證形狀不可放行／代價：放行片段內若有模型才看得出的機密，系統不再提醒／可被「放行片段以外含合約條款時最終等級不為 HIGH_RISK」證偽。
4. 選名單以金鑰庫主密鑰加密存成本機單一檔，全域生效；檔案存在卻讀不出時一律判高危／代價：主密鑰不可用時名單無法編輯，且每則都被擋／可被「名單檔損壞時雲端轉接器呼叫次數不為 0」證偽。
5. 選逐則標記隨會話輪次持久化，歷史重判時重新套用／代價：會話快照多存位置資料（不含原文副本）／可被「上一輪標黃的片段在下一輪歷史上下文中以原文出境」證偽。

## Why

負責人 2026-12-05 定位：「這個產品使用者應該保有可以送出境的權利，本產品是做輔助 提醒使用者高危並提供本地算力」，以及「判定時可以多攔 透過使用者不斷使用去養出符合自己合規的AI」。現況有兩個缺口。第一，被擋時只有規則層片段有位置（`services/gateway/src/hybrid_gateway/risk.py:89`「return finish("SENSITIVE"」之前的語意、注入、模型層都只回原因碼），使用者看不到是哪裡出問題。第二，被擋之後使用者完全無路可走，誤擋也沒辦法沉澱成規則。

## What Changes

- **紅黃標示**：回應新增 `highlights`，涵蓋所有導致高危的位置（規則、語意、注入、紅名單、使用者紅標、模型層判高危的那一塊），以及所有會被遮罩的位置。前端以紅色表示不出境、黃色表示遮罩後出境。
- **逐則標記**：使用者可以在送出前，或在被擋之後，於訊息上自行標黃（遮罩）、標紅（不出境）、標放行，再依標記重新送出。
- **人工覆寫**：被判高危時，前端提供「仍要送出」，並以頁內對話框做二次確認；類別含 `CREDENTIAL` 時須逐字輸入確認詞。gateway 會重新判定並核對使用者確認過的原因與類別，不符就拒絕。覆寫出境時規則層與黃色片段照樣遮罩，回應在本機還原。
- **三種名單**：放行、遮罩、不出境，以本機加密檔儲存並全域生效；提供 `GET/POST/DELETE /v1/rules`。每次修正之後，介面提示「存成規則」，讓名單隨使用而累積。
- **原因碼**：新增 `USER_BLOCK`、`RULES_UNAVAILABLE`、`USER_OVERRIDE`；`Span.type` 新增 `USER_MASK`。
- **稽核**：覆寫事件寫入日誌，只記請求 id、原原因碼、類別與路由，不記原文。
- **BREAKING（文件層）**：修訂 CLAUDE.md 基本紀律 3、先例正文「預設不出境」、ADR-0002，並新增 ADR-0005。

## Capabilities

### New Capabilities

- `custom-exposure-rules`：放行、遮罩、不出境三種名單的儲存、API、比對口徑與故障處理。
- `human-exposure-review`：紅黃標示、逐則標記、人工覆寫及其確認與稽核。

### Modified Capabilities

- `risk-classification`：判定器故障不出境的條件改為「未附有效人工覆寫」；名單與標記併入合併表；新增 `highlights` 輸出。
- `egress-routing`：路由需求增列覆寫路徑；判定器故障的情境改為「未附覆寫」。
- `persistent-conversations`：歷史上下文安全增列覆寫例外；逐則標記隨輪次持久化並在重判時套用。

## Impact

- gateway：`risk.py`、`rules.py`、`egress.py`、`conversation_context.py`、`api/conversations.py`、`app.py`，新增 `exposure_rules.py` 與 `api/rules.py`；不新增依賴（沿用 `cryptography` 的 Fernet）。
- web：`ChatResult.tsx`、`Conversations.tsx`、`SettingsPage.tsx`、`api.ts`、`conversationApi.ts`。
- `contracts/openapi.yaml`：新增 `Highlight`、`Mark`、`Override`、`Rule` 等 schema、`/v1/rules` 端點，並擴充原因碼與 `Span.type`。不動 SQLite schema；名單是獨立加密檔。
- 治理文件：CLAUDE.md（改完跑 `make sync-agents`）、`docs/discipline-precedents.md`、ADR-0002、新增 ADR-0005。
- 本地模型的輸入改變：放行片段改以中性占位符送入模型，對評估集讀數的影響要在實作輪以 `make gate-eval` 實錄。
- Followup（不阻塞，主人都是 @yue083139）：卡 `stricter-classifier`（依「判定時可以多攔」調嚴門檻或提示詞，會動評估集門檻）；卡 `personal-compliance-model`（以累積的修正做 few-shot 或微調本地模型）；正規表達式規則（本卡只收字面量）。
