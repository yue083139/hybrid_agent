# 高危處置三選一與會話標示介面 v0.3

版本：v0.3
檔位：S（出境路徑與遮罩口徑、`contracts/` 變更、修訂 #36 block-review-rules 已定的覆寫口徑與 ADR-0005；併入的會話標示介面本屬 B 檔，隨本卡走 S 檔流程）；主人：@yue083139；狀態：提案定稿 v0.3，負責人 2026-12-09 原話「一次全部做完 全部批准」——批准範圍：本卡全部決策（含三項未決照我的傾向）與 `contract-delta.md` 第 1～8 項契約差異；第 9 項 `ConversationTurn.revised_marks` 屬評審後新增欄位，依批准附帶條件「新增欄位先報再做」呈報後，負責人 2026-12-09 原話「第9項接受，分類器另立卡 終審通過合入」。
評審閉環否：提案輪雙通道已評（紅隊 NOT CLEARED 0B/3M/1m、架構 NOT CLEARED 0B/1M/3m），v0.2 依藥方 R1～R4、A1～A4 全數改稿；v0.2 回驗架構 CLEARED（1 項次要淨回歸 N2）、紅隊 NOT CLEARED 0B/1M（淨回歸 N1），v0.3 兩項已改，v0.3 回驗兩通道皆 CLEARED（紅隊：N1 的 `risk.py` 10 個返回點差集為空；架構：N2 的 MODIFIED 完整保留 4 個原情境），提案定稿；提案輪上限已用完。測試與門禁綠否：提案前探針 `services/gateway/tests/test_override_three_choices_probe.py` 8 passed（記錄現況，不是驗收）；`make gate-docs` 綠。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-097～M-108，皆 uncovered，守門皆「計畫新增」；不改既有行的覆蓋聲明（M-087～M-093 的聲明文字在實作輪隨 ADR-0005 修訂同步改寫，屬本卡 tasks 1.4）。

1. 選「`Override` 加必填 `mode`（`RAW`｜`MASK_ALL`），本機處理不走覆寫、改以 `target=ollama` 重送」／代價：契約加一個必填欄位（舊形狀的覆寫一律 422），另須修 `egress.dispatch` 讓 BLOCK 設定下的 `target=ollama` 也本地回答，會話的 `target` 會被這一輪改成 ollama、由前端 PATCH 改回／可被「缺 `mode` 的覆寫回 200」或「BLOCK 設定下 `target=ollama` 的高危請求 `route` 不為 `LOCAL`」證偽。
2. 選「原文照送＝只遮規則層憑證（`API_KEY`／`PASSWORD`）」，標紅、不出境名單、黃色、個資與模型、語意、注入標示全部以原文出境／代價：#36「紅色在任何路徑都不以原文出境」被推翻，覆寫的保護只剩憑證／可被「`RAW` 覆寫後雲端收到的文字含規則層憑證原文」或「含標紅字詞的占位符」證偽。
3. 選「自動替換為占位符＝所有 `BLOCK` 標示（含模型分段、語意、注入、標紅、名單、憑證、名單後備）＋黃色＋個資一律遮罩後直接出境，不再重判」／代價：模型分段是整塊（短訊息就是整則），常會整則只剩占位符；模型逐塊判定提早返回或故障後未判完的範圍標 `UNJUDGED` 一併遮掉（多塊訊息首塊高危時後段整段遮）；確定性層短路時模型沒判的文字以原文出境，確認畫面明示／可被「`MASK_ALL` 覆寫後雲端收到任一 `BLOCK` 標示範圍內的原文」、「首塊高危、後段另含高危字時雲端收到後段高危字」或「`MASK_ALL` 出境前本地分類器被再呼叫」證偽。
4. 選「兩種 mode 共用 #36 的核對與故障口徑」：未附有效覆寫、覆寫不符、確定性重算拋例外時一律零出境，每條出境路徑（`/v1/chat`、會話）× 每種 mode 各有一條「判定器故障且無有效覆寫 ⇒ 雲端 0 次」負例／代價：驗收案例數加倍／可被任一負例中假轉接器呼叫次數不為 0 證偽。
5. 選「會話標示改為淡色＋線型（紅實線、黃點線、綠虛線，濃淡預設 10%、可調 4～30% 存瀏覽器偏好），懸停卡片顯示詞、顏色與 gateway 回傳的來源，可改色與存成黑白名單；紅色改標『高危』」／代價：新增一個 localStorage 偏好鍵（須改 `apps/web/CLAUDE.md`）、歷史輪改色要新增 `PATCH …/turns/{request_id}/marks` 端點、憑證標示改用 `source=CREDENTIAL`（契約加值）／可被「濃淡讀回超出 4～30」「鍵盤無法走訪標示」「憑證卡片可存成白名單」「最淡或最濃時文字對比低於 4.5:1」「畫面仍以『不出境』說明紅色」證偽。

## 負責人 2026-12-09 裁定（原話）

1. 「給原文照送、本機處理或"自動替換為佔位符"按鍵後送出(自動全部替換為黃色)」：高危時，原本單一的「仍要送出」改為三個按鈕。
2. 「原文照送」範圍＝「憑證遮罩，其餘真原文」：只有規則層認得的憑證（API_KEY／PASSWORD）換成占位符；使用者標紅、不出境名單命中，以及模型、語意、注入標出的片段都以原文出境。這修訂了 #36「紅色與憑證在任何路徑都不以原文出境」的裁定，proposal 要明列被修訂的條文（block-review-rules proposal.md 決策 1、2，以及 design Goals:19、:58、:164）。
3. 「自動替換為占位符」重判仍高危時＝「直接送出遮罩版」：按下即等於覆寫，把所有紅色（含模型、語意、注入標示與使用者標紅、名單命中）都改成黃色遮罩，遮罩後的版本直接出境、不再重判。

## 負責人 2026-12-09 會話標示介面定案（原話）

- 「會話視窗要可以有淡色的紅(黑名單、高危)黃(遮罩出境)綠(白名單)顏色 移上去可以看到該單字phrase詳情，並編輯、保存成黑白rules」
- 「可以再淡一點點(這個放進可設定內容)」
- 「可以 就按照這個介面做」

介面參考設計畫布：https://claude.ai/artifact/Fx3khmEhxnHJAJqJQVoKzi （推薦版 A）。紅色的標註文字本來就要隨三選一一起改，所以併入本卡。

## 已裁事項（v0.1 未決，負責人 2026-12-09「一次全部做完 全部批准」）

1. 憑證確認詞（design D5）：兩種 mode 都保留。
2. BLOCK 設定下使用者選本地模型改為本地回答（design D4）：照規格改。
3. 歷史輪改色新增 `PATCH …/turns/{request_id}/marks` 端點（design UI4）：新增；冪等改看不變的 `marks`，事後修改寫 `revised_marks`。

## Why

#36 上線後，前端把所有 `BLOCK` 標示畫成紅色並標「不出境」（`apps/web/src/BlockReview.tsx:27`「if (highlights.length) highlights.forEach」、`:82`「title={{ block: "不出境"」），但覆寫時 `services/gateway/src/hybrid_gateway/risk.py:181`「spans = exposure.mask_spans(include_red=True)」只遮 `exposure.red`（使用者標紅與 deny 名單），模型、語意、注入的紅色以原文出境（探針 (a)，原樣輸出見 design「探針實錄」）。更糟的是模型分段在短訊息上涵蓋整則，前端據此顯示「整則將以遮罩送出」（`BlockReview.tsx:156`），實際卻整則原文出境。根源是 #36 四件套對「紅色」有兩種定義：proposal:20 指「所有導致高危的位置」，design:30 只指「`deny` 命中與 `BLOCK` 標記」。負責人裁定改成使用者明確三選一，各自說清楚送出什麼。

## 被本卡修訂的既有條文

| 出處 | 原文要點 | 修訂後 |
|---|---|---|
| block-review-rules `proposal.md` 決策 1 | 「覆寫時紅色與規則層認得的憑證一律遮罩」 | 覆寫分兩種 mode：`RAW` 只遮憑證；`MASK_ALL` 遮所有 `BLOCK` 標示＋黃色＋個資 |
| block-review-rules `proposal.md` 決策 2 | 「紅色使整則判高危，覆寫時紅色只以占位符出境」、代價「覆寫也只能送出占位符」 | 紅色仍使整則判高危；覆寫時依 mode，`RAW` 下紅色以原文出境 |
| block-review-rules `design.md:19` Goals | 「紅色與規則層辨識到的憑證，在任何路徑（含覆寫）都不以原文出境」 | 規則層辨識到的憑證在任何路徑都不以原文出境；紅色只在自動路徑與 `MASK_ALL` 下不以原文出境 |
| block-review-rules `design.md:58` | 「紅色併入遮罩集合，是為了同時成立……『紅色不出境』」 | 由本卡 design D2、D3 取代 |
| block-review-rules `design.md:164` Risks | 「紅色與規則層認得的憑證在任何路徑都只以占位符出境」 | 同 Goals 修訂 |
| ADR-0005 決策 3、4 | 覆寫時紅色片段只以占位符出境 | 加修訂註記指向本卡 |
| `docs/discipline-precedents.md`「預設不出境」末條 | 「紅色與規則層認得的憑證覆寫時仍遮罩」 | 改為「規則層認得的憑證覆寫時仍遮罩；紅色依使用者選的 mode」 |
| block-review-rules spec `human-exposure-review`「人工覆寫」等四條、`egress-routing`、`persistent-conversations` 各一條 | 見本卡 `specs/` 的 MODIFIED | 同左 |

## What Changes

- **三個按鈕取代「仍要送出」**（依畫布）：「自動替換為占位符後送出」（主按鈕）、「本機處理」、「原文照送（憑證仍遮罩）」，另保留「依標記重新送出」。「原文照送」一律走頁內確認對話框，逐項列出會以原文送出的內容；「自動替換」只在需要確認詞、整則占位符或模型未完成判定時開對話框。
- **`Override.mode`**（必填，`RAW`｜`MASK_ALL`）：`RAW` 的遮罩集合＝規則層憑證；`MASK_ALL` 的遮罩集合＝所有 `BLOCK` 標示＋黃色＋個資＋憑證，直接出境、不重判。核對（雜湊、原因、類別、確認詞）沿用 #36。
- **本機處理**：前端以 `target={provider:"ollama", model:<設定的本地模型>}`、新 `request_id` 重送，不帶 `override`；`egress.dispatch` 改為使用者選本地模型時一律本地回答（含 BLOCK 設定），與 egress-routing 規格既有條文一致。
- **`Span.type` 新增 `BLOCK_MASKED`**：`MASK_ALL` 下由模型、語意、注入、名單後備等 `BLOCK` 標示轉成的遮罩片段。
- **會話標示介面**（design UI1～UI5）：淡底色＋線型；濃淡偏好存 localStorage（設定頁調整）；懸停 300ms 顯示卡片、點擊固定、Tab／Enter／Esc 可及、觸控改底部抽屜、觸控目標 ≥ 44px；卡片內改色（沿用 `marks`）與存成規則（紅→`deny`、黃→`mask`、綠→`allow`，沿用 `POST /v1/rules`）；憑證不可改綠、不可存白名單；歷史輪同樣可懸停，改色經新端點持久化、只影響之後的上下文。
- **文案**：紅色標註改為「高危」、標記工具列的 `BLOCK` 改稱「標為高危」、設定頁名單改稱黑名單／遮罩名單／白名單；確認畫面不再說「紅色片段會以遮罩送出」。
- **`Highlight.source` 新增 `CREDENTIAL`、`UNJUDGED`**：規則層憑證的標示改用 `CREDENTIAL`，前端據此停用改綠，不自行判定；模型逐塊判定提早返回或故障後未判完的範圍標 `UNJUDGED`（BLOCK），`MASK_ALL` 一併遮掉，卡片顯示「模型未判定」。
- **會話覆寫的兩個修正**：重算固定使用首判選定的列，只移除未出境輪次、不重新取視窗；只要任一歷史列帶 BLOCK 標示就追加 `HISTORY` 標示（不看當則等級），`RAW` 對話框據此提醒。
- **單一本地回答條件**：`egress.answers_locally()` 供 `dispatch` 與會話路徑共用。
- **稽核**：覆寫稽核行加 `mode=RAW|MASK_ALL`；本機處理不是覆寫，沿用一般請求行。
- **契約**（第 1～9 項皆已批准；第 9 項 `ConversationTurn.revised_marks` 為 2026-12-09 呈報後批准）：見 `contract-delta.md`（`info.version` 0.4.0→0.5.0、`Override.mode` 必填、`Span.type` 加 `BLOCK_MASKED`、`Highlight.source` 加 `CREDENTIAL` 與 `UNJUDGED`、兩個 chat 端點的本地目標說明、新端點 `PATCH /v1/conversations/{conversation_id}/turns/{request_id}/marks` 與 `TurnMarksUpdate`、`Mark.description` 不再寫「不出境」、`ConversationTurn.revised_marks`）。

## Capabilities

### New Capabilities

（無）

### Modified Capabilities

- `human-exposure-review`：覆寫分兩種 mode、確認畫面揭露、稽核欄位、標示介面與懸停卡片（修訂 block-review-rules 的同名需求，歸檔順序須在 block-review-rules 之後）。
- `egress-routing`：覆寫後的遮罩集合依 mode；本地目標一律本地回答。
- `persistent-conversations`：會話覆寫依 mode 逐列與整體重算；歷史輪標記可事後修改；改寫 block-review-rules 的「逐則標記隨輪次持久化」，`revised_marks` 非 null 時取代 `marks`（重新套用與傳播皆同），避免兩卡歸檔後出現互斥的 MUST。

## Impact

- gateway：`models.py`（`Override.mode`、`Span.type`、`Highlight.source`）、`conversation_models.py`（`revised_marks`、舊憑證標示讀出時對應為 `CREDENTIAL`）、`history.py` 與 `api/conversations.py`（歷史輪標記端點）、`exposure.py`（遮罩集合依 mode）、`risk.py`（`apply_override`／`override_mask`）、`conversation_context.py`（逐列標示帶入重算）、`egress.py`（本地目標條件）、`api/conversations.py`（本地目標條件、稽核欄位）、`app.py`（稽核欄位）。不新增依賴。
- web：`BlockReview.tsx`（三按鈕、對話框、文案、標示改為可聚焦按鈕）、新增 `HighlightCard.tsx` 與 `highlightPreferences.ts`、`App.tsx`、`Conversations.tsx`（本機處理重送與 PATCH 改回 target、歷史輪標示）、`SettingsPage.tsx`（濃淡設定、名單名稱）、`App.css`（淡色與線型）、`api.ts`；`apps/web/CLAUDE.md` 放行濃淡偏好（改完 `make sync-agents`）。
- `contracts/openapi.yaml`：見 `contract-delta.md`，負責人 2026-12-09 已批准，實作輪 tasks 1.1 同步。
- 治理文件：ADR-0005 加修訂註記；`docs/discipline-precedents.md`「預設不出境」末條；block-review-rules 四件套不回改（已合入，以本卡為修訂出處），只在其 proposal 首屏加一行「部分決策由 override-three-choices 修訂」。
- 既有測試會改寫：`test_block_review.py` 的 `test_override_masks_red`、`test_override_with_red_mark_masks_marked_text`、`test_override_after_classifier_timeout`（`RAW` 下 email 以原文出境）等須按 mode 拆寫；`BlockReview.test.tsx` 的「仍要送出」案例改為三按鈕。
- Followup（不阻塞，主人 @yue083139）：卡 `stricter-classifier` 既有；模型分段改為句級定位（讓 `MASK_ALL` 不必整塊遮），另立卡 `model-span-localization`。
