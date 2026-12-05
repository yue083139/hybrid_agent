# Tasks v0.1

## 1. 契約與治理文件（先於實作）

- [ ] 1.1 `contracts/openapi.yaml` 按 design D6 新增 schema、端點、列舉值與錯誤碼；`uv run pytest ops/tests/test_contract_schema.py` 綠
- [ ] 1.2 新增 `docs/decisions/ADR-0005-人工審閱出境.md`，並在 ADR-0002 決策 3、4 加修訂註記指向 ADR-0005；`make gate-docs` 綠
- [ ] 1.3 CLAUDE.md 基本紀律 3 改為「無有效人工覆寫時」fail-closed，先例正文「預設不出境」同步改寫覆寫條；`git grep -n "判定失敗時放行\|手動覆寫" -- :/` 逐點改或登記有意不改；`make sync-agents && make gate-agents` 綠
- [ ] 1.4 `eval/acceptance/matrix.yaml` 新增 M-087～M-093（uncovered）；`make gate-docs` 綠

## 2. 名單儲存與 API（先寫驗收）

- [ ] 2.1 先寫 `tests/test_exposure_rules.py`：CRUD、409 重複、422 長度與憑證形狀、404、主密鑰不可用時 503、損壞時 503、原子寫入後重開仍在、日誌不含規則文字；確認紅
- [ ] 2.2 實作 `exposure_rules.py`（加密單檔、快取、比對 D5）與 `api/rules.py`，掛上同源防線與 `no-store`；2.1 轉綠

## 3. 判定鏈：標示、名單、標記（先寫驗收）

- [ ] 3.1 先寫 `tests/test_block_review.py`：每個確定性層各有 highlight、多層同時命中、語意錨點回推原文位置、模型塊範圍、MASK 與實際遮罩一致、deny／mask／allow 三語意、優先序、組合字元整則標紅、名單損壞零出境、標記越界 422 零出境；確認紅
- [ ] 3.2 改寫 `risk.classify` 為 D1 流程，`rules.py` 增 `USER_MASK`、偵測文字對照表，`injection_guard`／`semantic_rules` 回位置；3.1 綠且既有 `test_rules_masking.py`、`test_semantic_rules.py`、`test_injection_guard.py`、`test_merge_routing.py` 不退
- [ ] 3.3 `models.py` 加 `Highlight`、`Mark`、`Override` 與新原因碼；`/v1/classify`、`/v1/chat` 收 `marks`；`uv run pytest` 全綠

## 4. 人工覆寫（先寫驗收）

- [ ] 4.1 先寫覆寫負例與正例：故障後覆寫出境 1 次、原因不符 409 零出境、類別多出 409 零出境、憑證缺詞 422 零出境、憑證覆寫送出文字不含金鑰、目標本地 422、非高危時忽略、稽核日誌只含允許欄位；確認紅
- [ ] 4.2 實作 D2／D3 確定性重算與核對，`app.py` 寫稽核日誌；4.1 綠，`test_egress_failclosed.py` 不退

## 5. 會話路徑（先寫驗收）

- [ ] 5.1 先寫：上一輪標黃下一輪不出境原文、上一輪標紅下一輪高危、覆寫時歷史個資仍遮罩、`marks`／`override` 不同的冪等重送回 `REQUEST_CONFLICT`、舊輪次無新欄位可讀；確認紅
- [ ] 5.2 實作 D7：`ConversationChat`／`ConversationTurn` 新欄位、`prepare_context` 套標記與覆寫、`blocked()` 保留當則 highlights、`history.reserve` 比對；5.1 綠，`test_conversation_*.py` 不退

## 6. 前端（先寫驗收）

- [ ] 6.1 先寫 `apps/web/src/BlockReview.test.tsx`：紅黃綠上色、選取後工具列改標記、依標記重送帶 `marks`、「仍要送出」帶正確 `override`、憑證確認詞未填則停用、存成規則呼叫 `/v1/rules`、設定頁名單列出新增刪除；確認紅
- [ ] 6.2 實作 `ChatResult.tsx`、`Conversations.tsx`、`SettingsPage.tsx`、`api.ts`、`conversationApi.ts`；`npm test` 與 `npm run lint` 綠，`npm run build` 成功

## 7. 整合驗證

- [ ] 7.1 合併態全量 `make gate` 綠（含 `gate-eval` 讀數不退，貼原樣輸出）
- [ ] 7.2 真棧實錄：`make dev` 下以合成資料走「被擋→看紅標→改標記重送」「故障→覆寫」「存成規則→下則自動套用」三條路徑，截圖與日誌摘要貼 PR
- [ ] 7.3 實作輪雙通道評審（紅隊＋架構）派單並收斂；回填 proposal 首屏「評審閉環否」

## Workflow follow-up

- 負責人本機人工驗證後終審合入 `dev`
- 合入後 `/opsx:archive` 並同步主規格
- 另立卡 `stricter-classifier`、`personal-compliance-model`（主人 @yue083139）
