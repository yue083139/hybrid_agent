# 立卡證據與驗證

日期：2026-10-07。範圍：提案、批准後的正式契約、task 1～2 產品實作，以及 task 3.1 部分真棧與實作評審。

## 倉內現況

在本卡工作樹執行：

```text
rg -n 'const \[cloudModel|對話只留在|請選擇模型' apps/web/src/App.tsx
19:  const [cloudModel, setCloudModel] = useState("");
64:          <p className="muted">對話只留在這個分頁，重新整理即清空。</p>
75:                <label>{PROVIDER_NAMES[provider]} 模型<select value={cloudModel} onChange={(e) => setCloudModel(e.target.value)} disabled={busy || !models?.length} required><option value="">請選擇模型</option>{models?.map((id) => <option key={id} value={id}>{id}</option>)}</select></label>}</div>
```

## task 0.1 負責人裁定與真棧

負責人批准僅供本機 CLI 的探針入口：由 egress 取得並解密金鑰，明文不得出現在 stdout、stderr、log、例外或結果；不代表批准產品實作或契約變更。安全與架構測試 `14 passed`，ruff 通過，`gate-secrets: 0 findings`。

| 結果檔 | 模型 | medium／搜尋 | 延遲 | 用量 | 來源 |
|---|---|---|---:|---:|---:|
| `probes/results/2026-10-07-cloud-model-openai.json` | `gpt-6.1-sol` | passed／passed | 14032 ms | 8655 入／122 出 | 25 |
| `probes/results/2026-10-07-cloud-model-gemini.json` | `gemini-3.8-flash` | passed／passed | 9910 ms | 208 入／183 出／418 thinking | 4 |
| `probes/results/2026-10-07-cloud-model-anthropic.json` | `claude-sonnet-5-5` | passed／passed | 7536 ms | 14294 入／583 出 | 3 |

Gemini 曾兩次得到 HTTP 429，去敏原樣分存於 `2026-10-07-cloud-model-gemini-429-attempt-1.json` 與 `attempt-2.json`；換用有配額的金鑰後以相同模型、參數與合成題通過。失敗只回報例外類型與狀態碼，未保存上游本文。

## 官方做法對標

知識時點為上述日期；以官方文件確認概念，不把文件當帳號真棧證據。

- [OpenAI GPT-6 指南](https://developers.openai.com/api/docs/guides/latest-model)：模型選取與推理 effort 分開；本卡依此以模型 ID 加設定建模。
- [Gemini thinking](https://ai.google.dev/gemini-api/docs/thinking)：推理能力隨模型而異；本卡須逐模型能力表與探針，不推論三家都可共用參數。
- [OpenAI models](https://developers.openai.com/api/docs/models)：`gpt-6.1-sol` 支援 medium，標準價 US$2／US$10 每百萬輸入／輸出 token。
- [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing)：`gemini-3.8-flash` 於 2026-12-31 前標準價 US$0.75／US$3.75；thinking 計入輸出。
- [Claude Sonnet 5.5](https://platform.claude.com/docs/en/models/sonnet-5-5/overview)：`claude-sonnet-5-5` 支援 effort，標準價 US$2／US$10。

## 檢查

`openspec validate --all --strict --no-interactive`：

```text
Totals: 16 passed, 0 failed (16 items)
```

`openspec status --change cloud-model-tiers`：

```text
Progress: 4/4 artifacts complete
[x] proposal
[x] specs
[x] design
[x] tasks
```

契約已由負責人批准，提案雙通道已閉環；task 1～2 與修復前 `gate-pr` 完成。task 3.1 已完成四筆產品 API 真棧呼叫，但負責人介面驗收與逐筆 usage／成本證據仍待完成；task 3.2 實作雙通道評審已完成。修復後 `make -f Makefile gate` 的 PR 門禁全綠，但 eval 部分因既有 Ollama 預熱三次皆 `NOT_READY` 而失敗，故全量門禁未綠。

## 提案評審

S 檔提案紅隊與架構通道各完成一輪。首次分別為 `NOT CLEARED(2B/2M/1m)`、`NOT CLEARED(2B/1M/0m)`；藥方落於 commit `547e85f`，原通道回驗皆為 `CLEARED`。負責人於 2026-10-07 在對話中明確裁定「批准」v0.2 契約增補草案；task 0.3 完成，下一步依門禁先寫 task 1 紅測試。


## 純文件門禁實錄

執行 `make gate-docs`，退出碼 0：

```text
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 16 passed, 0 failed (16 items)
gate-agents: 0 處漂移
```

文件門禁綠；此段為提案階段紀錄。實作雙通道評審與產品全量門禁狀態見下文。

## task 1 紅燈基線

- gateway：`4 failed, 37 passed`；失敗來自尚無能力 schema、`reasoning_effort` 參數與三家映射，原樣摘要存於 `probes/results/2026-10-07-cloud-model-tiers-red-gateway.txt`。
- Web：`3 failed`；失敗來自主力未自動選取、競態後未選新廠商主力及未顯示無合格主力，原樣摘要存於 `probes/results/2026-10-07-cloud-model-tiers-red-web.txt`。

## task 2 綠燈實錄

```text
gateway 全套：434 passed in 31.71s
gateway 目標／fail-closed／搜尋／路由：117 passed in 19.18s
Web 全套：6 files passed，50 tests passed（新增重載期間停用送出的回歸測試）
ESLint：退出碼 0
TypeScript：退出碼 0
Ruff：All checks passed!
gate-pr：退出碼 0（gateway 434、ops 92、Web 49；繁中、秘密、OpenSpec、agents 門禁全綠）
```

正式契約已落 `ReasoningEffort`、`ModelTier`、具名 `ProviderModel` 及可選 `Target.reasoning_effort`；舊請求省略強度仍維持既有語意。

## task 3.1 產品真棧（部分完成）

以隔離的暫時本機棧執行：Ollama `cloud.disabled=true`、gateway `/readyz=ok`，再由正式 `/v1/chat` 送合成問題。安全 metadata 原樣存於 `probes/results/2026-10-07-cloud-model-tiers-product-stack.json`；未保存問題、回答本文、來源網址或憑證。

| 選取 | 模型／設定 | 路由 | 延遲 | 來源 | 結果 |
|---|---|---|---:|---:|---|
| 主力 | OpenAI `gpt-6.1-sol`／medium | SAFE → CLOUD | 19,804 ms | 20 | passed |
| 主力 | Gemini `gemini-3.8-flash`／medium | SAFE → CLOUD | 25,602 ms | 0 | passed；本次不可宣稱產品搜尋成功 |
| 主力 | Anthropic `claude-sonnet-5-5`／medium | SAFE → CLOUD | 13,817 ms | 0 | passed；本次不可宣稱產品搜尋成功 |
| 其他（封存） | OpenAI `gpt-4o-mini`／省略 effort | SAFE → CLOUD | 10,895 ms | 11 | passed |

三家主力成本沿用 task 0.1 同模型、同 medium 探針估算：OpenAI 約 US$0.01853、Gemini 約 US$0.00241、Anthropic 約 US$0.03442。產品回應不含 token usage，因此不能為本次四筆各自重算成本，封存模型本次成本記為不可觀測；此缺口與負責人 Web 模型切換／收合實測尚未完成，故 task 3.1 暫不勾選。

## S 檔實作紅隊首輪與修復

紅隊回報 `NOT CLEARED(0B/1M/0m)`：重載期間 `models` 暫時為 null，但舊 `cloudModel` 仍啟用送出，請求會漏掉主力 `medium`。回報原文存於 `implementation-review-red.review-red.md`。新增 `ModelSelection.test.tsx` 測試後，未修正時輸出 `1 failed, 3 passed`，失敗判據為重載期間送出按鈕未停用；修正後目標測試 `4 passed`，全 Web `50 passed`，ESLint 與 TypeScript 均退出碼 0。藥方為送出按鈕要求目前選取仍存在於當前模型 metadata，已提交於 `1967544`。紅隊同通道回驗 `CLEARED`，架構通道 `CLEARED`；兩報告分別存於 `implementation-review-red-recheck.review-red.md`、`implementation-review-arch.review-arch.md`。架構派單 §1 範圍終點誤列為 `46961c9`，但 §0／§8 與實際檢視使用 `1967544`，評審已註記此派單瑕疵。評審工作樹因執行環境限制未實跑測試，測試證據以本工作樹實跑結果為準。

## 修復後全量門禁實錄

執行 `make -f Makefile gate`：lint、型別檢查、gateway `434 passed`、ops `92 passed`、Web `50 passed`、繁中／秘密／OpenSpec／agents 門禁均通過；最後 `gate-eval` 預熱三次皆回 `NOT_READY`，輸出 `incomplete_or_invalid_results`、`warmup_not_ready`，命令退出碼 1。此工作樹未停止或改動原有服務；task 3.2 的全量門禁仍未完成。

## 2026-10-10 負責人裁定與 PR 返修

負責人原文：「gate-eval是issue還未解決的問題先放，返修p2後合入」；「**重載後會自動替換失效的手選模型**使用cookie之類的瀏覽器內容儲存」；「若保存的模型失效預設可以用主力模型(放行)」。

據此使用 localStorage 按廠商只保存手選模型 ID；仍有效者跨重新整理及切廠商恢復，失效者允許回退同廠商主力 medium，無主力仍等待手選。瀏覽器禁用儲存時不阻止分頁內選取及對話。未改動分類鏈、契約或 gate-eval 門檻；既有 gate-eval issue 暫不阻塞合入，但仍報紅。task 3.1 介面手驗與逐筆成本仍未完成，不因本次裁定自動勾選。

修正前永久負例原樣摘要見 probes/results/2026-10-10-cloud-model-tiers-repair-red.md；修正後探針目標測試 6 passed in 9.17s，Web 目標測試 8 passed。完整 gate-pr 與定點回驗結果待追加。

有意不改：proposal-review-red.md 與 proposal-review-arch.md 是歷史提案派單，保留當時「等待重選、不自動加價」斷言；本次主力回退裁定以更新後的 proposal／design／specs 為準。未建立跨會話記憶檔；本工作樹沒有 .env，不讀取其他工作樹的真憑證。

### 返修完成證據

紅隊同通道定點回驗受評 commit dec06bb，結論 CLEARED，原文見 repair-review-red.review-red.md。評審獨立實跑探針 6 passed，追加成功欄位帶失敗資訊負例皆退出 1；Web 原有 8 passed，另加重載失效回退及三家偏好隔離測試後 10 passed。後續僅更新既有 Web 儲存斷言、測試儲存隔離與收尾文件，未改生產程式。

完整 make -f Makefile gate-pr 最終退出碼 0，原樣摘要：

```text
All checks passed!
439 passed in 51.36s
92 passed in 7.46s
 Test Files  6 passed (6)
      Tests  54 passed (54)
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 13 passed, 0 failed (13 items)
gate-agents: 0 處漂移
```

前置環境失敗：首輪 ops 的七項鉤子測試誤用 C:/windows/system32/bash.EXE，退出 127 並回報 Windows 路徑不存在；改以 C:/Program Files/Git/bin 優先置入 PATH 後 92 passed，未改鉤子或門檻。次輪 Web 的三個舊「localStorage 全空」斷言與負責人保存模型偏好要求衝突；改為精確只允許各廠商模型 ID 並在每個測試前清儲存後，全 Web 54 passed。App.test.tsx:68 的全空斷言針對本地對話，故有意不改；ModelSelection.test.tsx:77 的單項儲存數量斷言繼續證明只保存模型 ID。

返修 HEAD 包含 origin/dev 3b330af（git merge-base --is-ancestor origin/dev HEAD 退出 0），無額外合流差異；返修 git diff --check 5b8e872 HEAD 無輸出。

評審雙通道既有結論與本次紅隊回驗：綠；gate-pr：綠；全量 gate-eval：既有紅，本次依負責人裁定未重跑且暫不阻塞。task 3.1 手驗與逐筆成本、task 3.2 全量門禁及矩陣收尾仍保留未完成，主人 @yue083139。
不都綠，紅在既有 gate-eval issue、歸因尚缺同機同模型基線對照。
