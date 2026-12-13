# 任務

## 0. 提案
- [x] 0.1 探針 `probes/answer_language_probe.py`，實錄 `probes/results/2026-12-13-answer-language-probe.txt`
- [x] 0.2 提案輪雙通道評審：紅隊 NOT CLEARED 0B/1M/3m、架構 NOT CLEARED 0B/2M/1m，v0.2 已落（design「v0.2 返修對照」）
- [x] 0.3 負責人 2026-12-13 批准 `contract-delta.md`；預設值裁 NONE

## 1. 先寫驗收
- [x] 1.1 `services/gateway/tests/test_answer_language.py`：列舉讀寫、檔不存在＝DEFAULT、不合法＝FALLBACK 取 NONE、資料根不可用 503 且生效值不變、422 不回顯、415（M-216）
- [x] 1.2 同檔：雲端三家假轉接器收到的 `system` 以語言句開頭、與自訂指示以空行相接；本機假 Ollama `/api/chat` 首則為 `role=system` 同句；NONE 且無指示時不帶 `system`、呼叫參數與快照相同；`/v1/chat` 與會話兩條路徑皆驗；ZH_HANS 常數等於探針句；dispatch 對列舉外的值拋錯；架構測試：system 只由常數表與 Attachment 組成（M-217）
- [x] 1.3 同檔：判定器故障且無覆寫＋雲端目標＋處置 BLOCK ⇒ 轉接器與本機 `/api/chat` 皆 0 次；處置 LOCAL ⇒ 雲端 0 次、本機 system 為語言句；BLOCK 路由 0 次；分類與注入偵測請求不含任何語言句；WITHHELD 時 system 只含語言句、不含指示文字；日誌不含句子；改 `test_custom_instructions_egress.py` 兩條斷言並加 ZH_HANT 參數化（D9）（M-218）
- [x] 1.4 `ops/tests/test_contract_schema.py` 新端點與 schema；`apps/web/src/AnswerLanguage.test.tsx` 單選、PUT 本體只含列舉、失敗保留原選擇、FALLBACK 提示（M-219）

## 2. 實作
- [x] 2.1 契約（批准後）；`answer_language.py`、`api/answer_language.py`、`egress.py`、`app.py`、`api/conversations.py`、`api/keys.py`
- [x] 2.2 `SettingsPage.tsx`、`api.ts`

## 3. 驗證
- [x] 3.1 變異實錄（`probes/results/2026-12-13-answer-language-mutations.txt`，七條全紅）：dispatch 不帶語言句 ⇒ 1.2 紅；語言句併入使用者訊息 ⇒ 1.3 紅；FALLBACK 改回 DEFAULT 值 ⇒ 1.1 紅
- [x] 3.2 真棧實錄：`probes/answer_language_live.py`（真 gateway 進程內＋真本機 Ollama）三輪，實錄 `probes/results/2026-12-13-answer-language-live.txt`；「遮罩訊息＋EN」需真雲端，改由假轉接器單元測試 `test_masked_message_with_language_line_restores` 覆蓋，真雲端未跑
- [x] 3.3 實作輪雙通道評審：紅隊 CLEARED（0B/0M/0m）、架構 CLEARED（0B/0M/0m）；followup：A-5 措辭改「拒絕非本機 Origin」（不帶 Origin 的請求可過 OriginGuard，屬既有口徑）、資料控制清除不含設定檔一句補進稿
- [ ] 3.4 合併態 `make gate-pr`（負責人 2026-12-13 裁跳過 `gate-eval`）；aa187de 單卡態 rc=0（gateway 1189 passed、ops 335、web 309、openspec 40、zh-hant 0、agents 0 漂移）
- [x] 3.6 合入 dev #61（storage-isolation）後跟進：PUT 改看 `settings_available`；`test_storage_isolation.py` 設定寫入矩陣納入回答語言（改測試後 3 failed，改程式後全綠）
- [ ] 3.5 負責人終審
