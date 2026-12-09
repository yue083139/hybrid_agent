# Tasks v0.3

## 0. 提案期（本批）

- [x] 0.1 提案前探針 `services/gateway/tests/test_override_three_choices_probe.py` 實錄現況 (a)～(d)，8 passed，原樣輸出入 design「探針實錄」
- [x] 0.2 四件套＋`contract-delta.md` v0.1；矩陣 M-097～M-107，v0.2 增 M-108（皆 uncovered，守門「計畫新增」）；`make gate-docs` 綠
- [x] 0.3 提案輪雙通道評審（紅隊 NOT CLEARED 0B/3M/1m、架構 NOT CLEARED 0B/1M/3m）；v0.2 依 R1～R4、A1～A4 改稿
- [x] 0.3.1 開方 agent 回驗 v0.2：架構 CLEARED（次要淨回歸 N2）、紅隊 NOT CLEARED 0B/1M（N1）；v0.3 改稿
- [x] 0.3.2 回驗 v0.3 的 N1、N2 落點：兩通道皆 CLEARED（紅隊 N1：`risk.py` 10 個返回點差集為空；架構 N2：MODIFIED 完整保留 4 個原情境），提案定稿
- [x] 0.4 負責人 2026-12-09「一次全部做完 全部批准」：三項未決照傾向、`contract-delta.md` 第 1～8 項批准、第 9 項呈報後負責人 2026-12-09 原話「第9項接受，分類器另立卡 終審通過合入」（原話已入 contract-delta 狀態行與 proposal 首屏）

## 1. 契約與治理文件（先於實作）

- [x] 1.1 依批准的 `contract-delta.md` 改 `contracts/openapi.yaml`；`uv run pytest ops/tests/test_contract_schema.py` 綠
- [x] 1.2 ADR-0005 決策 3、4 加修訂註記指向本卡；`docs/discipline-precedents.md`「預設不出境」末條改寫；block-review-rules `proposal.md` 首屏加一行「決策 1、2 與 design Goals、D2 末段、Risks 首條由 override-three-choices 修訂」
- [x] 1.3 訂正落全：`git grep -n -e "紅色不出境" -e "紅色片段會以遮罩" -e "紅色與規則層" -e "不出境" -e "仍要送出" -- :/` 逐點改或登記有意不改（原樣輸出貼 PR）
- [x] 1.3.1 訂正 `services/gateway/src/hybrid_gateway/risk.py:162-164` 註解「請求模型已先擋下本地目標；這裡是縱深防禦，狀態碼與契約的 409 一致。」中過時的「契約的 409」（契約對本地目標覆寫定的是 422），改為說明縱深防禦回 409 `OVERRIDE_STALE` 的理由
- [x] 1.4 `apps/web/CLAUDE.md` 放行濃淡偏好（design UI1）；矩陣 M-087～M-093 中被修訂的聲明文字同步；`make sync-agents && make gate-agents && make gate-zh-hant` 綠

## 2. 先寫驗收（全部先紅）

- [x] 2.1 gateway `tests/test_override_modes.py`：D1（缺 `mode` 422 零出境、本地目標附 mode 422）、D2 `test_raw_sends_everything_but_credentials`、D3 七種 `BLOCK` 來源與整則、`test_mask_all_unjudged_tail_masked`（多塊、首塊高危、後段含高危字，斷言雲端不含後段高危字）、`test_mask_all_does_not_reclassify`、D10 `test_credential_highlight_source`、D11 `test_unjudged_tail_highlighted`／`test_unjudged_after_model_failure`（參數化五種：逾時、單塊輸出無效、`UNMATCHED`、偵測器輸出無效、標記撞名；皆斷言 `MASK_ALL` 時雲端不含該塊原文）／`test_no_unjudged_on_deterministic_short_circuit`、D8 稽核含 `mode`、遷移 `test_legacy_credential_highlight_mapped`
- [x] 2.2 gateway `tests/test_override_failclosed_modes.py`（D9）：`test_failclosed_no_override`（`/v1/chat`、會話 × 判定器逾時且未附覆寫）；`test_failclosed_matrix`（`/v1/chat`、會話 × `RAW`、`MASK_ALL` × {雜湊不符、原因不符、類別不符、缺確認詞、缺 `mode`、`exposure=None`＋其餘有效的覆寫、重算拋例外}，判定器皆故障）⇒ 假轉接器呼叫 **0 次**；變異實錄：`apply_override` 的 `except` 改放行時「重算拋例外」列轉紅
- [x] 2.3 gateway `tests/test_local_processing.py`（D4）：BLOCK 設定下 `target=ollama` 本地回答、Ollama 全掛 `LOCAL_UNAVAILABLE`、兩者雲端 0 次；會話路徑同兩案，另斷言會話路徑在 BLOCK 設定＋`target=ollama` 時走 `store.run_with_lease`（替身計數 1 次）；架構測試 `test_answers_locally_single_source`（`api/conversations.py` 匯入 `egress.answers_locally`、不自寫條件）
- [x] 2.4 gateway `tests/test_block_review_conversation.py` 增 D7 各案（含 `test_conversation_override_keeps_first_pass_rows`：超過 8 輪＋1 輪 `LOCAL`，`MASK_ALL` 成功且遮罩對到正確列；`test_history_highlight_even_when_current_high_risk`）與 UI4 三案（`test_patch_turn_marks_affects_next_context`、`test_patch_turn_marks_rejects_pending_and_invalid`（含保留中 409 `CONVERSATION_BUSY`）、`test_patch_turn_marks_keeps_idempotency`）
- [x] 2.5 web：`BlockReview.test.tsx`（D6 三按鈕、對話框、`override.mode`、本機處理按鈕三種狀態、UI5 文案）、`HighlightCard.test.tsx`（UI2、UI3）、`highlightPreferences.test.ts` 與 `contrast.test.ts`（UI1，含負例）、`Conversations.test.tsx`（本機處理後 PATCH 改回 target、歷史輪改色呼叫標記端點）
- [x] 2.6 改寫被本卡推翻的既有測試（`test_override_masks_red`、`test_override_with_red_mark_masks_marked_text`、`test_override_after_classifier_timeout` 等依 mode 參數化），逐條列於 PR「有意改寫」段；跑一次確認 2.1～2.5 皆紅（原樣輸出貼 PR）

## 3. 實作

- [x] 3.1 `models.py`：`Override.mode`、`Span.type` 加 `BLOCK_MASKED`、`Highlight.source` 加 `CREDENTIAL` 與 `UNJUDGED`、`TurnMarksUpdate`；`conversation_models.py`：`revised_marks`、讀出舊輪次時 `RULE`＋`BLOCK` 對應為 `CREDENTIAL`
- [x] 3.2 `exposure.py`：`override_spans(mode, block_highlights)`；`deterministic_highlights` 憑證改 `CREDENTIAL`
- [x] 3.3 `risk.py`：逐塊迴圈的每個返回點經單一 helper 追加 `UNJUDGED`（D11：有效判定後提早返回自下一塊起、未拿到有效判定的例外與非例外返回自本塊起）；`apply_override`／`override_mask` 依 mode；不再呼叫模型
- [x] 3.4 `conversation_context.py`：`select_context` 回傳列識別鍵；`override_context` 固定用首判列、只移除未出境輪次、依 mode 重算、整體標示映射整列；`HISTORY` 標示改為只看歷史列；列標記與傳播讀 `revised_marks ?? marks`
- [x] 3.5 `egress.py` 匯出 `answers_locally()`，`dispatch` 與 `api/conversations.py` 共用；稽核行加 `mode`（`app.py`、`api/conversations.py`）
- [x] 3.6 `history.py`＋`api/conversations.py`：已完成輪次標記端點（寫 `revised_marks`、保留中 409 `CONVERSATION_BUSY`、冪等比對只看 `marks`）
- [x] 3.7 web：三按鈕與對話框、`HighlightCard.tsx`、`highlightPreferences.ts`、設定頁濃淡、`App.css` 淡色與線型、本機處理重送與 PATCH 改回、歷史輪標示與改色、文案
- [x] 3.8 刪除提案前探針 `test_override_three_choices_probe.py`（由 2.1～2.3 取代；其中 `test_d_block_action_target_ollama_is_refused` 應已轉紅，刪前跑一次貼 PR 作為修正生效證據）
- [x] 3.9 `make gate-pr` 綠；`git grep -n "不出境" -- apps/web/src ':!*.test.*'` 原樣輸出貼 PR

## 實作輪實錄（2026-12-09）

- 驗收先紅：新測試 67 項在原碼跑出 `42 failed, 25 passed`（D1～D4、D7、D8、D10、D11 全紅；D9 中「判定器故障零出境」類 25 項原碼已綠，屬既有保護，轉紅的是缺 `mode` 與重算拋例外兩案 8 項）。
- D7 驗收落在 `tests/test_override_modes_conversation.py`（未併入 `test_block_review_conversation.py`，避免與 #36 夾具耦合）；UI4 各案（含保留中 409、冪等）同檔，先在原碼跑出 `4 failed`（端點 404）；契約第 9 項 `revised_marks` 因回應即含該欄、契約比對測試不可分割，與 UI4 實作同在最後一段提交。
- 現況探針刪除：D4 落地後 `test_d_block_action_target_ollama_is_refused` 與 (a)～(c) 皆轉紅（gateway 全量 `31 failed` 中含探針 6 項），屬修正生效證據。
- D9 變異實錄：`apply_override` 的 `except` 改為放行（回 SAFE＋原文）後 `test_failclosed_matrix` 轉紅 `4 failed, 24 passed`（/v1/chat × 兩 mode × {exposure 缺失、重算拋例外}）；會話路徑 4 案仍綠，因 `override_context` 組裝結果時讀不到重算狀態而拋例外，屬第二道保護。還原後 `30 passed`。
- design D4 第 106 行斷言更正（e24f599）：本機處理輪次在後續一般請求仍進上下文並整段重判，驗收 `test_local_processing_then_cloud_turn_rejudges_history`。

## 4. 真棧實錄

- [ ] 4.1 `make dev`＋本機 Ollama＋真雲端供應商一家（真金鑰只經金鑰庫，不入庫）：三按鈕各走一次（含 BLOCK 設定下本機處理、`MASK_ALL` 整則占位符），截圖與 gateway 日誌（只含允許欄位）貼 PR；雲端不可用時寫明未完成段
- [ ] 4.2 介面實測：鍵盤只用 Tab／Enter／Esc 完成一次改色與存成規則；濃淡調到 4% 與 30% 各截圖；粗指標模擬下開抽屜

## 5. 實作輪評審與合入

- [ ] 5.1 實作輪雙通道（紅隊＋架構，上限 1 輪，只掃 diff），派單前 `Skill(review-dispatch)`；斷言清單取 design 各決策證偽欄
- [ ] 5.2 藥方由開方 agent 回驗；偏離 design 的決策回提案改稿（准入第 5 條），PR 首屏列「design 決策 → 實作落點」對照表
- [ ] 5.3 合併態（併入最新 `origin/dev` 後）全量 `make gate` 綠，報「都綠否」；提交訊息標 `[SECURITY]`；負責人終審
