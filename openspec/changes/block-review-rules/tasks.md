# Tasks v0.3

## 1. 契約與治理文件（先於實作）

- [x] 1.1 `contracts/openapi.yaml` 按 design D6 新增 schema、端點、列舉值與錯誤碼；`uv run pytest ops/tests/test_contract_schema.py` 綠
- [x] 1.2 ADR-0005 定稿；ADR-0002 決策 3、4，ADR-0003（歷史任一步失敗不得出境），ADR-0004（SQLite 結構範圍）各加修訂註記指向 ADR-0005；`make gate-zh-hant gate-secrets` 綠
- [x] 1.3 CLAUDE.md 基本紀律 3 改為「無有效人工覆寫時」fail-closed，先例正文「預設不出境」同步改寫；`git grep -n -e "判定失敗時放行" -e "手動覆寫" -e "不得出境" -e "預設不出境" -e "不離開本機" -- :/` 逐點改或登記有意不改（結果貼 PR）；`make sync-agents && make gate-agents` 綠
- [x] 1.4 矩陣 M-087～M-093 隨四件套 v0.2 同步；`make gate-zh-hant` 綠

## 2. 憑證辨識補強（先寫驗收）

- [x] 2.1 先寫 `tests/test_rules_masking.py` 新案例：合成私鑰整塊遮罩（有 END 與無 END）、密碼遮到行尾；確認紅
- [x] 2.2 改 `rules.py` 私鑰與密碼規則；2.1 綠，既有 `test_rules_masking.py`、`test_merge_routing.py` 不退

## 3. 名單儲存與 API（先寫驗收）

- [x] 3.1 先寫 `tests/test_exposure_rules.py`：CRUD、409 重複、422 長度與憑證形狀、404、金鑰庫不可用時 503、密文竄改時判定 `RULES_UNAVAILABLE` 且零出境、`user_version=1` 缺表時 `VaultUnavailable`、舊庫升級後金鑰仍可解密、金鑰庫未初始化時名單視為空、只有名單而主密鑰缺失時拒絕初始化、日誌不含規則文字；確認紅
- [x] 3.2 改 `vault.py`（建表、`user_version`、`validate_existing` 兩狀態並逐列解密名單、名單 CRUD）與 `storage_ops.py`（有資料判斷計入名單）、新增 `api/rules.py`（同源防線、`no-store`）；3.1 綠，既有 `test_vault_*.py`、`test_storage_*.py` 不退

## 4. 判定鏈：前處理、標示、名單、標記（先寫驗收）

- [x] 4.1 先寫 `tests/test_block_review.py`：各確定性層都有 highlight、多層同時命中（原因碼 `CREDENTIAL`）、語意錨點與注入命中回推原文位置、模型塊範圍、MASK 與實際遮罩一致、三種名單語意與優先序、D5 比對口徑十種寫法、命中次數不符整則標紅（注入法證明會紅）、標記越界或重疊 422 零出境；確認紅
- [x] 4.2 新增 `exposure.py`（`prepare_exposure`、比對、偵測文字對照表），改寫 `risk.classify` 為 D1，`injection_guard`／`semantic_rules` 回位置；4.1 綠，既有 `test_semantic_rules.py`、`test_injection_guard.py`、`test_classifier_prompt.py` 不退
- [x] 4.3 `models.py` 加 `Highlight`、`Mark`、`Override`、新原因碼與 `Span.type`；`/v1/chat` 收 `marks`，`/v1/classify` 回 `highlights` 並套用名單（契約 `ClassifyRequest` 未加 `marks`，實作輪回稿）；`uv run pytest` 全綠

## 5. 人工覆寫（先寫驗收）

- [x] 5.1 先寫：故障後覆寫出境 1 次、雜湊不符 409 零出境、挪用別則 409 零出境、原因不符與類別多出 409 零出境、憑證缺詞 422 零出境、憑證與私鑰本體覆寫後不出境、紅色覆寫後只以占位符出境、目標本地 422、非高危時忽略、重算拋例外零出境、稽核日誌只含允許欄位；確認紅
- [x] 5.2 實作 `risk.apply_override`（D2、D3），`app.py` 接上 `/v1/chat` 並寫稽核日誌；5.1 綠，`test_egress_failclosed.py` 不退

## 6. 會話路徑（先寫驗收）

- [x] 6.1 先寫：上一輪標黃且雲端回答引用占位符、下一輪不出境原文；標記輪次滑出窗口（第 10 輪）仍不出境原文；覆寫時先前走本地的輪次不進上下文；上一輪標紅下一輪高危；覆寫時歷史個資仍遮罩；合併後才核對覆寫（歷史 `SEMANTIC_RULE`＋當則 `MODEL_FLAGGED` 的情境依合併結果判有效）；`current_highlights` 以當則碼位表示；歷史高危帶 `HISTORY` 標示；`marks` 不同的冪等重送回 `REQUEST_CONFLICT`；舊輪次無新欄位可讀；確認紅
- [x] 6.2 實作 D7：`ConversationChat`／`ConversationTurn` 新欄位、`prepare_context` 套標記、字面值傳播、合併後呼叫 `apply_override`、`current_highlights`、`history.reserve` 比對 `marks`；6.1 綠，`test_conversation_*.py` 不退

## 7. 前端（先寫驗收）

- [x] 7.1 先寫 `apps/web/src/BlockReview.test.tsx`：雜湊固定測試向量與後端一致、紅黃綠上色、選取後工具列改標記、依標記重送帶 `marks`、「仍要送出」帶正確 `override`（原因、類別、雜湊）且使用新 `request_id`、憑證確認詞未填則停用、`RULES_UNAVAILABLE` 與整則紅色的固定文案、存成規則呼叫 `/v1/rules`、設定頁名單列出新增刪除；確認紅
- [x] 7.2 實作 `ChatResult.tsx`、`Conversations.tsx`、`SettingsPage.tsx`、`api.ts`、`conversationApi.ts`；`npm test` 與 `npm run lint` 綠，`npm run build` 成功

## 8. 整合驗證

- [x] 8.1 合併態全量 `make gate` 綠（含 `gate-eval` 讀數不退，貼原樣輸出；`gate-openspec` 既有的 3 個紅燈另行登記）
  - 2026-12-05 讀數：本分支 `gate-eval` FAIL（high_risk_recall 0.938、original_sensitive_safe 4、residual_exposed 2、english_sensitive_safe 1）；同機同模型 dev 5e53ab4 基線 FAIL（high_risk_recall 0.938、original_sensitive_safe 5、masked_cloud_rate 0.733、residual_exposed 1）。差異案例（ZR10、EH07、ZH25、ZH28）兩邊各重跑 6 次分佈一致，屬 qwen3:4b 判定浮動，非本卡退步；負責人 2026-12-05 對話裁定接受此讀數
- [ ] 8.2 真棧實錄：`make dev` 下以合成資料走「被擋→看紅標→改標記重送」「故障→覆寫」「存成規則→下則自動套用」三條路徑，截圖與日誌摘要貼 PR
  - 2026-12-05 實錄（Gemini 目標、合成資料）：被擋→整則紅、本地回答；改三段為遮罩重送→gateway 放行出境、供應商回 502；存成不出境規則→下則只標「鳳凰計畫」碼位 5–9、`USER_BLOCK`、本地回答；停 Ollama→`LOCAL_UNAVAILABLE` 拒絕、零出境，仍要送出→覆寫被接受、出境、供應商回 502。雲端回答段未完成（OpenAI／Anthropic 列模型即錯，Gemini 連無害訊息也 `PROVIDER_ERROR`）；截圖因瀏覽器擷取逾時未取得。未打勾
  - 實錄發現覆寫稽核行在出境成功後才寫、供應商失敗時無紀錄；負責人 2026-12-05 裁定本卡直接修：稽核移到出境前（`app.py`、`api/conversations.py`），規格補「供應商失敗仍留稽核」情境，兩條路徑各一永久測試，先紅後綠
- [x] 8.3 實作輪雙通道評審（紅隊＋架構）派單並收斂；回填 proposal 首屏「評審閉環否」

## Workflow follow-up

- 負責人本機人工驗證後終審合入 `dev`
- 合入後 `/opsx:archive` 並同步主規格
- 另立卡 `stricter-classifier`、`personal-compliance-model`（主人 @yue083139）
