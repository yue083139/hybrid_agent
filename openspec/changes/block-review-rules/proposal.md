# 人工審閱出境：紅黃標示、人工覆寫與三種自訂名單 v0.3

版本：v0.3
修訂：決策 1、2 與 design Goals、D2 末段、Risks 首條由 override-three-choices 修訂（覆寫依 `mode` 決定紅色以原文或占位符出境，負責人 2026-12-09 裁）。
檔位：S（風險分級口徑、出境路徑、`contracts/` 與 SQLite 結構變更、修訂 ADR-0002／0004 與基本紀律「預設不出境」）；主人：@yue083139；狀態：實作完成，實作輪雙通道已評並回驗；契約差異與 SQLite 結構變更（`exposure_rules`、`user_version=1`）負責人 2026-12-05 對話批准；gate-eval 未達門檻（dev 基線同樣未達、無系統性退步）；真棧實錄的雲端出境段因三家供應商皆回錯未完成。
評審閉環否：提案輪紅隊、架構雙通道已評（首評各 2B），v0.2 定點回驗兩通道皆 0B，v0.3 落稿；實作輪雙通道（紅隊 0B1M、架構 0B2M1m，同一主病：本地回答失敗改寫原因碼使名單警示消失）全數落地，開方 agent 回驗兩通道皆 CLEARED；兩輪上限已用完。測試與門禁綠否：gateway 635 passed、web 74 passed、ops 69 passed，lint／typecheck／gate-zh-hant／gate-secrets／gate-agents 綠；gate-openspec 紅在 dev 既有三張舊卡；gate-eval 未跑（本機 Ollama 未停用雲端，前置檢查照設計拒用）。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-087～M-093，皆 uncovered；不改既有行的覆蓋聲明。

1. 選「人工覆寫可推翻任何高危原因（含判定器故障與憑證）」，覆寫綁內容雜湊、憑證另須確認詞，覆寫時紅色與規則層認得的憑證一律遮罩／代價：基本紀律 3 收窄為「無有效人工覆寫時故障不出境」，ADR-0002 決策 3、4 被修訂；規則層認不得的憑證形狀覆寫後以原文出境（對話框明示）／可被「未附覆寫、覆寫不符或雜湊不符時，任一判定器故障下雲端轉接器呼叫次數不為 0」證偽。
2. 選三種名單＋逐則標記：放行（白）、遮罩（黃）、不出境（紅）；紅色使整則判高危，覆寫時紅色只以占位符出境／代價：誤標的紅色要使用者自己取消，覆寫也只能送出占位符／可被「任何路徑下紅色片段原文出現在雲端轉接器收到的文字中」證偽。
3. 選放行為片段級：放行片段不送憑證以外的任何偵測層，其餘文字照跑全鏈；憑證與紅色不可放行／代價：放行片段內若有模型才看得出的機密，系統不再提醒／可被「放行片段以外含合約條款時最終等級不為 HIGH_RISK」證偽。
4. 選名單存進金鑰庫 `vault.db` 新表（規則文字加密，`user_version` 標記結構版本），全域生效；任一列讀不出或金鑰庫不可用時一律判高危／代價：一條 SQLite 結構變更，回滾須先移除新表／可被「竄改一列名單密文後雲端轉接器呼叫次數不為 0」證偽。
5. 選逐則標記隨會話輪次持久化，且黃、紅標記的字面值傳播到之後上下文的每一列（含已還原的助手回答）／代價：同一字面值在後續對話中一律被遮或擋，使用者要解除得自己改／可被「標黃片段經雲端回答引用、本機還原後，在之後任一輪上下文（含標記輪次已滑出窗口時）以原文出境」證偽。

## Why

負責人 2026-12-05 定位：「這個產品使用者應該保有可以送出境的權利，本產品是做輔助 提醒使用者高危並提供本地算力」，以及「判定時可以多攔 透過使用者不斷使用去養出符合自己合規的AI」。現況有兩個缺口。第一，被擋時只有規則層片段有位置（`services/gateway/src/hybrid_gateway/risk.py:89`「return finish("SENSITIVE"」之前的語意、注入、模型層都只回原因碼），使用者看不到是哪裡出問題。第二，被擋之後使用者完全無路可走，誤擋也沒辦法沉澱成規則。

## What Changes

- **紅黃標示**：回應新增 `highlights`，涵蓋所有導致高危的位置（規則、語意、注入、紅名單、使用者紅標、模型層判高危的那一塊），以及所有會被遮罩的位置。前端以紅色表示不出境、黃色表示遮罩後出境。
- **逐則標記**：使用者可以在送出前，或在被擋之後，於訊息上自行標黃（遮罩）、標紅（不出境）、標放行，再依標記重新送出。
- **人工覆寫**：被判高危時，前端提供「仍要送出」，並以頁內對話框做二次確認；類別含 `CREDENTIAL` 時須逐字輸入確認詞。gateway 會重新判定，核對內容雜湊與使用者確認過的原因、類別，不符就拒絕。覆寫出境時規則層片段、黃色與紅色片段都照樣遮罩，回應在本機還原。
- **憑證辨識補強**：私鑰改為整塊遮到 `END` 行，密碼改為遮到行尾，覆寫時憑證本體不會出境。
- **三種名單**：放行、遮罩、不出境，存進金鑰庫 `vault.db` 新表（文字加密）並全域生效；提供 `GET/POST/DELETE /v1/rules`。每次修正之後，介面提示「存成規則」，讓名單隨使用而累積。
- **原因碼**：新增 `USER_BLOCK`、`RULES_UNAVAILABLE`、`USER_OVERRIDE`；`Span.type` 新增 `USER_MASK`、`USER_BLOCK`。
- **稽核**：覆寫事件寫入日誌，只記請求 id、原原因碼、類別與路由，不記原文。
- **BREAKING（文件層）**：修訂 CLAUDE.md 基本紀律 3、先例正文「預設不出境」、ADR-0002、ADR-0003（歷史上下文不出境）與 ADR-0004（SQLite 結構範圍），並新增 ADR-0005。

## Capabilities

### New Capabilities

- `custom-exposure-rules`：放行、遮罩、不出境三種名單的儲存、API、比對口徑與故障處理。
- `human-exposure-review`：紅黃標示、逐則標記、人工覆寫及其確認與稽核。

### Modified Capabilities

- `risk-classification`：判定器故障不出境的條件改為「未附有效人工覆寫」；名單與標記併入合併表；新增 `highlights` 輸出。
- `egress-routing`：路由需求增列覆寫路徑；判定器故障的情境改為「未附覆寫」。
- `persistent-conversations`：歷史上下文安全增列覆寫例外；逐則標記隨輪次持久化並在重判時套用。

## Impact

- gateway：`risk.py`、`rules.py`、`vault.py`、`conversation_context.py`、`api/conversations.py`、`history.py`、`app.py`，新增 `exposure.py`（前處理與比對）與 `api/rules.py`；`egress.py` 不改；不新增依賴（沿用 `cryptography` 的 Fernet）。
- web：`ChatResult.tsx`、`Conversations.tsx`、`SettingsPage.tsx`、`api.ts`、`conversationApi.ts`。
- `contracts/openapi.yaml`：新增 `Highlight`、`Mark`、`Override`、`Rule` 等 schema、`/v1/rules` 端點，並擴充原因碼與 `Span.type`。
- SQLite：`vault.db` 新增 `exposure_rules` 表並設 `user_version=1`（design D4），屬資料庫結構變更，須負責人批准。
- 治理文件：CLAUDE.md（改完跑 `make sync-agents`）、`docs/discipline-precedents.md`、ADR-0002、新增 ADR-0005。
- 本地模型的輸入改變：放行片段改以中性占位符送入模型，對評估集讀數的影響要在實作輪以 `make gate-eval` 實錄。
- Followup（不阻塞，主人都是 @yue083139）：卡 `stricter-classifier`（依「判定時可以多攔」調嚴門檻或提示詞，會動評估集門檻）；卡 `personal-compliance-model`（以累積的修正做 few-shot 或微調本地模型）；正規表達式規則（本卡只收字面量）；擴充規則層憑證形狀（覆寫時才能遮罩更多格式）。
