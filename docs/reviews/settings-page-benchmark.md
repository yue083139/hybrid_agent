# 設定頁對標研究：商用與開源聊天介面設定項對照

研究日期與所有來源存取日期：2026-12-09。只研究、不改產品程式；檔位為作者初判，依 CLAUDE.md「拿不準取高一檔」，負責人可降檔。

## 摘要（5 行）

1. 九個產品的設定頁可歸成八類；本專案現有設定頁只覆蓋「供應商金鑰」「出境名單」與兩項唯讀設定（高危處置、分類模型），外觀與對話行為類偏好全無。
2. 開源介面（Open WebUI、LibreChat、LobeHub、Chatbox）在外觀與對話行為上最細，商用三家則把重心放在個人化、記憶與資料控制；思考區塊預設展開、送出鍵、自動捲動、程式碼換行皆有開源先例。
3. 適用本專案且屬 B 檔、只存瀏覽器端的第一批共 8 項，以負責人已證實的「紅黃綠標示濃淡（預設 10%，範圍 4～30%）」居首；其餘為推得需求。
4. 第二批 8 項都碰契約或出境路徑（S 檔），包括高危預設處置改為可寫、會話保留期限、刪除全部與匯出、連網搜尋開關、自訂指示；記憶、訓練使用開關、分享連結、多使用者管理判為不適用。
5. 未決一項：介面偏好寫 localStorage 目前只有「模型 ID 偏好」經 cloud-model-tiers 批准，新增偏好鍵須在 B 卡內補 web-console 規格差異；我傾向單一鍵加白名單驗證，不阻塞本研究。

## 0. 判讀約定與本專案現況

- 圖例：**有**＝來源明載；**未見**＝已讀來源未提及（不等於確定沒有）；**未查得**＝該產品此類官方來源無法取得或讀不到全文。「（摘）」表示只取得搜尋摘要、未讀全文。
- 本專案現況（工作樹 `origin/dev` 2b80504）：
  - `apps/web/src/SettingsPage.tsx`：「目前設定」唯讀顯示 `high_risk_action`、`classifier_model`；三家供應商金鑰（存、刪、測試連線、只顯示末四碼）；出境名單（放行／遮罩／不出境）。
  - `contracts/openapi.yaml` 的 `/v1/settings` 只有 GET，摘要寫「唯讀；寫入另立卡」；`Settings` 只含上述兩欄。
  - `services/gateway/src/hybrid_gateway/config.py`：`high_risk_action` 只收 LOCAL／BLOCK，來源為環境變數 `HYBRID_HIGH_RISK_ACTION`。
  - `apps/web/src/modelPreferences.ts`：每家供應商的模型 ID 偏好存 localStorage（cloud-model-tiers 批准）；其餘介面偏好目前無任何保存。
  - `apps/web/src/ChatResult.tsx`：本地思考以 `<details className="thinking">` 呈現，無 `open` 屬性，即預設收合。
  - `apps/web/src/App.css`：`mark.hl-block`／`hl-mask` 用不透明底色（`#6b2a2a`、`#68572c`），`hl-allow` 用底線；尚無濃淡變數。
  - `openspec/specs/persistent-conversations/spec.md`：live 紀錄保留至手動刪除，受管備份 7 天清理。
  - `openspec/specs/cloud-web-search/spec.md`：SAFE／SENSITIVE 出境時一律附官方搜尋工具，無使用者開關。

## 1. 對照表

欄位縮寫：GPT＝ChatGPT；CL＝Claude.ai；GM＝Gemini（消費版，標 Ent 者為 Gemini Enterprise）；OW＝Open WebUI；LC＝LibreChat；LH＝LobeHub（LobeChat）；JAN＝Jan；ALLM＝AnythingLLM；CB＝Chatbox。來源代號見第 6 節。

### 1.1 外觀

| 設定項 | GPT | CL | GM | OW | LC | LH | JAN | ALLM | CB |
|---|---|---|---|---|---|---|---|---|---|
| 主題（系統／淺／深） | 有 [G4摘] | 有 [A1] | Ent 有 [M3]；消費版未查得 | 有 [O2] | 有 [L1] | 有 [H1] | 有 [J1] | 未查得 | 有（自訂深色配色）[B1] |
| 強調色 | 有，含自訂 hex [G4摘] | 未見 | 未見 | 有（colors）[O2] | 未見 | 有 [H1] | 程式碼配色 [J1] | 未查得 | 有 [B1] |
| 字型／字級 | 桌面版有 UI 與程式碼字級 [G6]；網頁版未見 | 介面字型、回答字型（含 OpenDyslexic、Atkinson Hyperlegible），無字級 [A1] | 未見 | UI Scale、Font Family [O1] | Message Font Size、UI scale [L1] | 介面字型、等寬字型、訊息字級 [H1] | 未見 | 未查得 | 字級（只作用於訊息）[B1] |
| 密度／寬版 | 未見 | 未見 | Ent 有 comfortable／compact [M3] | widescreenMode [O1] | Maximize chat space [L1] | 未見 | 未見 | 未查得 | 側欄寬度 [B1] |
| 介面語言 | 未查得 | 有（偏好語言文章）[A2] | Ent 跟隨 Google 帳戶，介面內不可設 [M3] | 有 [O2] | 有 [L1] | 有 [H1] | 未見 | 未查得 | 有 [B1] |
| 無障礙／高對比 | 桌面版 Contrast [G6] | 讀寫障礙友善字型 [A1] | 未見 | highContrastMode [O1] | 未見 | 未見 | 未見 | 未查得 | 未見 |

### 1.2 對話行為

| 設定項 | GPT | CL | GM | OW | LC | LH | JAN | ALLM | CB |
|---|---|---|---|---|---|---|---|---|---|
| 送出鍵（Enter／Ctrl+Enter） | 桌面版有 [G6]；網頁版未見 | 未見 | 未見 | ctrlEnterToSend [O1] | Press Enter to send [L1] | 未查得 | 未見 | 未查得 | 快捷鍵可自訂 [B1] |
| 預設模型 | 未見 | 模型選單在輸入框旁，逐對話切換 [A7摘] | 未見 | Set as default [O2] | modelSelect、presets [L2] | 未查得 | 逐模型設定 [J1] | 工作區模型覆寫（摘，第三方）[N2] | 未見 |
| 串流呈現 | 未見 | 未見 | 未見 | chatFadeStreamingText [O1] | Smooth streaming text [L1] | Response Animation [H1] | 未見 | 未查得 | 可關閉串流 [B1] |
| 思考區塊預設展開 | 未見 | 思考開關與 effort 在模型選單 [A7摘]，展開與否未見 | 未見 | expandDetails（近似）[O1] | Open Thinking Dropdowns by Default [L1] | 執行中展開工具步驟 [H1] | 未見 | 未查得 | 自動收合深度思考（版本行為）[B1] |
| 自動捲動 | 未見 | 未見 | 未見 | scrollOnResponseGeneration [O1] | 開啟對話時捲到最新 [L1] | Auto-scroll during AI replies [H1] | 未見 | 未查得 | 未見（只有捲動修正）[B1] |
| 程式碼換行／摺疊 | 未見 | 未見 | 未見 | collapseCodeBlocks（摺疊）[O1] | 未見 | 程式碼高亮主題 [H1] | 程式碼配色 [J1] | 未查得 | 自動換行、可摺疊 [B1] |
| 自動產生標題 | 未見 | 未見 | 未見 | title.auto [O1] | 未見 | 未見 | 未見 | 未查得 | 有 [B1] |
| 預設暫時對話 | 暫時對話為模式，非設定 [G2] | 未見 | 未見 | temporaryChatByDefault [O1] | Temporary Chat by default [L1] | 未見 | 未見 | 未查得 | 未見 |

### 1.3 個人化

| 設定項 | GPT | CL | GM | OW | LC | LH | JAN | ALLM | CB |
|---|---|---|---|---|---|---|---|---|---|
| 自訂指示／語氣 | Custom instructions、Base style and tone [G5摘] | Instructions for Claude、專案指示 [A3]；Styles 只見文章標題 [A2] | Personal context／Saved info [M2摘] | 個人系統提示 [O2] | presets、agents [L2] | Agent 回答語言 [H1] | 未見 | 工作區系統提示（摘，第三方鏡像） | 未見 |
| 記憶 | Reference saved memories／chat history [G1] | Generate memory from chats、Search and reference chats [A4摘] | Saved info＋參照過往對話 [M2摘] | 有 [O3] | Reference saved memories [L1] | 未查得 | 未見 | memories 功能頁（摘）[N1] | 未見 |

### 1.4 資料與隱私

| 設定項 | GPT | CL | GM | OW | LC | LH | JAN | ALLM | CB |
|---|---|---|---|---|---|---|---|---|---|
| 保留期限 | 刪除後 30 天內永久刪除（政策，非設定）[G3] | 依訓練設定 30 天或 5 年（政策）[A5摘] | 自動刪除 3／18／36 個月或不刪，預設 18 個月 [M1] | 未見 | 管理員 retentionMode、temporaryChatRetention（預設 720 小時）[L2] | 未見 | 未見 | 未查得 | 未見 |
| 匯出 | 有 [G2] | Settings > Privacy > Export data [A6] | 未查得 | Import & Export [O4] | 匯入有、匯出未見 [L1] | 設定以網址分享 [H2摘] | 資料夾可開啟／搬移 [J1] | 未查得 | 選擇會話備份 [B1] |
| 刪除全部 | Delete all [G3] | 重設記憶（摘）[A4]；刪全部對話未查得 | All time 刪除 [M1] | 封存區永久刪除 [O4] | Delete all chats [L1] | 未查得 | Factory Reset，需輸入 RESET [J1] | 未查得 | 未見 |
| 訓練／遙測 | Improve the model for everyone [G2] | Help improve（Settings > Privacy）[A5摘] | Keep Activity，關閉仍可能保留約兩個月 [M1] | 未見 | Allow analytics [L1] | 未見 | analytics 預設關（摘）[J2] | 遙測可關（摘）[N3] | 未見 |
| 封存／分享連結 | Archive all、管理分享連結 [G2][G3] | 未見 | Ent 管理分享 [M3] | Archived、Shared Chats [O4] | Archive all、Shared chats [L1] | 未見 | 未見 | 未查得 | 未見 |

### 1.5 模型與供應商

| 設定項 | GPT | CL | GM | OW | LC | LH | JAN | ALLM | CB |
|---|---|---|---|---|---|---|---|---|---|
| 各供應商金鑰 | 不適用（自家） | 不適用 | 不適用 | 管理員 Connections [O2] | 使用者 Provider API keys、一鍵撤銷 [L1] | keyVaults [H2摘] | Model Providers [J1] | 未查得 | 未查得 |
| temperature 等參數 | 未見 | 未見 | 未見 | Advanced settings [O2] | parameters（管理員決定是否顯示）[L2] | 未查得 | Temperature、Top P 等逐模型 [J1] | LLM Temperature（第三方）[N2] | 全域模型參數、max token [B1] |
| 推理強度／思考開關 | 未見 | effort 與 thinking [A7摘] | 未見 | 未見 | 未見 | 未見 | 未見 | 未查得 | 思考強度 [B1] |
| 系統提示 | 見自訂指示 | 見自訂指示 | 見自訂指示 | 有 [O2] | 經 presets／agents [L2] | 未查得 | 未見 | 工作區（摘） | 未見 |

### 1.6 工具

| 設定項 | GPT | CL | GM | OW | LC | LH | JAN | ALLM | CB |
|---|---|---|---|---|---|---|---|---|---|
| 網頁搜尋 | 未查得 | 逐對話開關；Team／Enterprise 由管理員在 Capabilities 開 [A8摘] | 未查得 | 管理員 Features＋使用者預設 webSearch [O1][O2] | 管理員 webSearch [L2] | 未查得 | 未見 | 未查得 | 未見 |
| 檔案 | Library [G3] | 未查得 | 未查得 | Files [O4] | fileSearch、Manage files [L1][L2] | 未查得 | 未見 | 文件工作區（摘）[N1] | 未見 |
| 連接器／外部應用 | Connected apps [G1] | 未查得 | Connected Apps（摘）[M4] | 工具 [O2] | MCP servers [L2] | 未查得 | 未見 | 未查得 | 未見 |

### 1.7 通知、快捷鍵與帳號安全

| 設定項 | GPT | CL | GM | OW | LC | LH | JAN | ALLM | CB |
|---|---|---|---|---|---|---|---|---|---|
| 完成通知／提示音 | 桌面版 turn completion [G6] | 休息提醒與勿擾時段（只見標題）[A2] | 未見 | notificationSound（摘）[O1] | 回覆通知、提示音、分頁未讀數 [L1] | 未見 | 未見 | 未查得 | 未見 |
| 快捷鍵自訂 | 桌面版有 [G6] | 未見 | 未見 | 快捷鍵頁（摘） | 未見 | 未見 | 未見 | 未查得 | 有 [B1] |
| 多因素驗證／工作階段 | MFA（第三方）[G7] | 未查得 | 未查得 | 密碼 [O2] | 2FA、passkeys [L1] | 未查得 | 不適用（桌面單機） | 未查得 | 不適用 |

### 1.8 管理員項目

| 產品 | 管理員可設 |
|---|---|
| GPT | 未查得（本次只查個人版） |
| CL | Team／Enterprise 擁有者開關網頁搜尋、記憶可用性、匯出按鈕 [A4摘][A6][A8摘] |
| GM | 公司與學校帳號不能自管活動紀錄與自動刪除 [M1] |
| OW | Connections、Features、Models、預設介面設定（`DEFAULT_INTERFACE_SETTINGS`，只套用未自訂者）、Users、RBAC／SSO [O1][O2] |
| LC | `librechat.yaml` 的 interface 區：功能顯隱、權限種子、保留政策（retentionMode）、條款同意視窗 [L2] |
| LH | 環境變數與網址分享設定（摘）[H2] |
| JAN | 單機：HTTPS Proxy、忽略 SSL 憑證、資料夾、Factory Reset [J1] |
| ALLM | 遙測可用 `DISABLE_TELEMETRY` 關閉（摘）[N3]；多使用者管理未查得 |
| CB | 啟動時執行、自動更新、更新頻道 [B1] |

## 2. 對應本專案

檔位依 CLAUDE.md 分檔表：碰風險分級口徑、出境路徑、憑證、`contracts/` 屬 S；使用者可感知的介面行為屬 B；文案屬 C。保存位置：「瀏覽器」指 localStorage 偏好（不含對話內容與金鑰）；「後端＋契約」指 gateway 保存並須改 `contracts/openapi.yaml`（因此至少 S）。

| 候選設定 | 適用？ | 檔位 | 保存位置 | 需求來源與理由 |
|---|---|---|---|---|
| 紅黃綠標示濃淡 | 適用 | B | 瀏覽器 | **已證實**：負責人 2026-12-09 要求「預設 10%，範圍 4～30%」 |
| 本地思考預設展開／收合 | 適用 | B | 瀏覽器 | 推得：local-thinking-fold 已定預設收合，LC 有同類開關；預設值維持收合 |
| 主題（系統／淺／深） | 適用 | B | 瀏覽器 | 推得：現只有深色；九家中七家明載（另 Gemini Enterprise 有） |
| 訊息字級 | 適用 | B | 瀏覽器 | 推得：OW、LC、LH、CB 皆有 |
| 送出鍵 | 適用 | B | 瀏覽器 | 推得：繁中注音／倉頡輸入法以 Enter 選字，易誤送；OW、LC 有 |
| 自動捲動 | 適用 | B | 瀏覽器 | 推得：OW、LC、LH 有 |
| 程式碼換行 | 適用 | B | 瀏覽器 | 推得：CB 有 |
| 會話欄預設展開 | 適用 | B | 瀏覽器 | 推得：`Conversations.tsx` 目前固定預設開啟 |
| 寬版／密度 | 適用（低優先） | B | 瀏覽器 | 推得：OW、LC 有 |
| 強調色、自訂字型 | 不適用 | — | — | 紅黃綠是風險語意色，開放強調色易與風險色混淆 |
| 介面語言 | 不適用 | — | — | 全專案限定繁體中文（`make gate-zh-hant`） |
| 預設雲端模型 | 已有 | B | 瀏覽器 | cloud-model-tiers 已批准逐供應商保存；可在設定頁加「清除偏好」 |
| 高危預設處置 LOCAL／BLOCK 改可寫 | 適用 | S | 後端＋契約 | 推得：現為環境變數唯讀，契約已寫「寫入另立卡」 |
| 分類模型選擇 | 適用（維持唯讀） | S | 後端（環境變數） | 風險分級口徑；`config.py` 註解已明示改預設要走卡 |
| 自訂指示／系統提示 | 適用（後置） | S | 後端加密＋契約 | 進模型可見面且隨請求出境，須同受風險判定與遮罩 |
| temperature 等參數 | 不適用（暫） | — | — | 需求未證實；三家商用皆不給一般使用者調 |
| 記憶（跨會話自動萃取） | 不適用 | — | — | 會把歷史內容再注入出境請求，與 ADR-0003 歷史上下文規則及 ADR-0005 的知情出境衝突；需求未證實 |
| 會話保留期限 | 適用 | S | 後端＋契約 | 推得：現 live 紀錄保留至手動刪除；GM、LC 有 |
| 匯出全部會話 | 適用 | S | 後端＋契約 | 推得：明文落地即離開加密庫，須明示 |
| 刪除全部會話 | 適用 | S | 後端＋契約 | 推得：GPT、GM、LC 有 |
| 訓練使用開關 | 不適用 | — | — | 本專案不訓練模型；改在設定頁放各供應商 API 資料政策說明（C 檔文案） |
| 分享連結 | 不適用 | — | — | 分享即出境，與產品定位相違 |
| 連網搜尋開關 | 適用 | S | 後端＋契約（或請求欄位） | 推得：現 SAFE／SENSITIVE 一律附搜尋工具，關閉可縮小出境面 |
| 檔案上傳設定 | 不適用（暫） | — | — | 尚無檔案功能 |
| 連接器／MCP | 不適用 | — | — | 擴大出境面，需另立架構決策 |
| 通知 | 不適用（暫） | — | — | 單機同步回答，需求未證實；本地長回答時可再議（B） |
| 快捷鍵自訂 | 不適用（暫） | — | — | 需求未證實 |
| 多因素驗證、帳號、多使用者 RBAC | 不適用 | — | — | 單人本機、無帳號體系；來源限制以 Host 白名單與同源處理 |

## 3. 本專案特有、別家沒有但應該有的設定

| 設定 | 檔位 | 保存 | 安全考量 |
|---|---|---|---|
| 紅黃綠標示濃淡（預設 10%，4～30%） | B（作者初判，見下方未決） | 瀏覽器 | 標示是使用者覆寫前辨識高危片段的主要線索；下限 4% 保證可見；`hl-allow` 為底線、不在濃淡範圍內；值須白名單夾限，讀到超界或非數值回退 10% |
| 高危預設處置 LOCAL／BLOCK | S | 後端＋契約（`PUT /v1/settings`） | 兩值皆零出境，但改變路由語意；寫入須同源檢查、寫入失敗維持原值，不得出現第三值或「放行」 |
| 覆寫對話框預設選項 | S | 瀏覽器或後端 | 只允許預設停在非出境選項（本地處理／取消）；任何「預設送出」或「記住我的選擇」都會削弱 ADR-0005 的二次確認，應禁止 |
| 會話保留期限 | S | 後端＋契約 | 自動刪除須涵蓋受管備份並明示 7 天政策；刪除失敗須明示，不得靜默 |
| 本地思考預設收合 | B | 瀏覽器 | 思考只在 route=LOCAL 出現，不出境；預設維持收合 |
| 遮罩預覽預設展開 | B | 瀏覽器 | 讓使用者在出境前看到占位符後實際送出的文字；只呈現 gateway 回傳欄位，不在前端判定 |
| 停用某家雲端供應商 | S | 後端＋契約 | 屬出境路徑；停用後該家須零呼叫，含模型清單與連線測試 |
| 覆寫稽核紀錄檢視 | S | 後端＋契約 | 只顯示時間、類別、雜湊與路由，不含原文（CLAUDE.md 日誌規範） |
| 分類逾時秒數 | S | 後端（環境變數） | 風險分級口徑；逾時仍須 fail-closed，建議只唯讀顯示 |

未決（我傾向＋阻不阻塞）：
- 標示濃淡檔位：我傾向 B，因不改 gateway 欄位、負責人已定下限；若負責人認為濃淡影響「知情出境」，改按 S。不阻塞第一批立卡。
- 介面偏好保存：web-console 規格只批准模型 ID 偏好寫 localStorage；我傾向第一批以單一鍵（例如 `hybrid-agent.ui-prefs`）存 JSON，逐欄白名單驗證，失敗回預設，並在 B 卡補規格差異。不阻塞。

## 4. 建議分批

### 第一批（B 檔，純介面偏好，只存瀏覽器，不改契約）

1. 紅黃綠標示濃淡（預設 10%，4～30%）｜B｜瀏覽器——負責人已證實，且現有不透明底色需改 CSS 變數才能實現。
2. 本地思考預設展開／收合｜B｜瀏覽器——已有 `<details>`，只差預設值來源，改動最小。
3. 主題（系統／淺／深）｜B｜瀏覽器——對標普及度最高；須同步驗證紅黃綠在淺色下仍可辨。
4. 訊息字級｜B｜瀏覽器——四個開源對手皆有，純 CSS。
5. 送出鍵（Enter／Ctrl+Enter）｜B｜瀏覽器——繁中輸入法選字誤送是可預見痛點。
6. 自動捲動｜B｜瀏覽器——本地長回答時使用者常需上捲閱讀。
7. 程式碼換行｜B｜瀏覽器——長行程式碼在窄視窗不易讀。
8. 會話欄預設展開｜B｜瀏覽器——現固定開啟，小螢幕佔版面。

### 第二批（需改契約或屬 S 檔）

1. 高危預設處置 LOCAL／BLOCK 改可寫｜S｜後端＋契約——契約已預告「寫入另立卡」，是設定頁最直接的缺口。
2. 會話保留期限｜S｜後端＋契約——目前只能手動刪除，對機密對話是長期風險。
3. 刪除全部會話｜S｜後端＋契約——商用三家與 LC 皆有，需處理備份邊界。
4. 匯出全部會話｜S｜後端＋契約——明文落地須明示並記稽核。
5. 連網搜尋開關｜S｜後端＋契約——縮小出境面的使用者選擇。
6. 停用某家雲端供應商｜S｜後端＋契約——比刪金鑰更明確的「不出境到某家」。
7. 覆寫對話框預設選項（只限非出境選項）｜S｜瀏覽器——屬覆寫流程，須紅隊確認不削弱二次確認。
8. 自訂指示／系統提示｜S｜後端加密＋契約——進模型可見面，須同受判定與遮罩，排最後。

## 5. 查不到或只取得摘要的來源

- **big-AGI**：搜尋未取得任何官方設定文件，整欄未列入對照表。
- **AnythingLLM**：官方文件站（docs.anythingllm.com 多頁）回 403，外觀、Interface、多使用者管理未查得；工作區設定只取得第三方指南與搜尋摘要。
- **LobeHub**：英文外觀頁 404，改讀義大利文路徑同一頁；模型供應商、記憶、資料匯出頁未查得。
- **Chatbox**：未找到官方設定說明頁，只用官方更新紀錄推得設定項名稱。
- **ChatGPT**：網頁版 General（語言、送出鍵）、Notifications、Security 未查得官方說明；Security 只有第三方 PCWorld；桌面版設定頁 [G6] 為 Codex 桌面版，不等同網頁版。
- **Claude.ai**：Styles、休息提醒、記憶、隱私訓練、網頁搜尋文章只取得標題或搜尋摘要；刪除全部對話未查得。
- **Gemini**：消費版主題與匯出未查得；外觀資料取自 Gemini Enterprise，只作旁證。
- 商用產品介面隨分批推出變動，來源間選單名稱有出入者（如 Claude 記憶位於 Your Claude 或 Memory），以來源原文為準並已標「摘」。

## 6. 來源（存取日期皆 2026-12-09）

- [G1] OpenAI, Memory FAQ — https://help.openai.com/en/articles/8590148-memory-faq
- [G2] OpenAI, Data controls in ChatGPT — https://help.openai.com/en/articles/7730893-data-controls-faq
- [G3] OpenAI, Deleting and archiving chats in ChatGPT（摘）— https://help.openai.com/en/articles/8809935-deleting-and-archiving-chats-in-chatgpt
- [G4] OpenAI, Updating your visual experience on ChatGPT（摘）— https://help.openai.com/en/articles/11958281-updating-your-visual-experience-on-chatgpt
- [G5] OpenAI, Customizing your ChatGPT personality（摘）— https://help.openai.com/articles/11899719-customizing-your-chatgpt-personality
- [G6] OpenAI, ChatGPT desktop app settings（Codex 桌面版）— https://learn.chatgpt.com/docs/app/settings
- [G7] PCWorld（第三方）— https://www.pcworld.com/article/3219033/using-chatgpt-change-these-5-settings-before-you-do-anything-else.html
- [A1] Anthropic, Customizing your appearance settings — https://support.claude.com/en/articles/8887527-customizing-your-appearance-settings
- [A2] Anthropic, Personalization and settings 文章清單 — https://support.claude.com/en/collections/18031818-personalization-and-settings
- [A3] Anthropic, Understanding Claude's personalization features — https://support.claude.com/en/articles/10185728-understanding-claude-s-personalization-features
- [A4] Anthropic, Use Claude's chat search and memory（摘）— https://support.claude.com/en/articles/11817273-use-claudes-chat-search-and-memory
- [A5] Anthropic, How do I change my model improvement privacy settings（摘）— https://privacy.claude.com/en/articles/12109829-how-do-i-change-my-model-improvement-privacy-settings
- [A6] Anthropic, Export your Claude data — https://privacy.claude.com/en/articles/9450526
- [A7] Anthropic, Change the model, effort, and thinking settings（摘）— https://support.claude.com/en/articles/8664678-change-the-model-effort-and-thinking-settings
- [A8] Anthropic, 網頁搜尋（摘）— https://support.claude.com/en/articles/10684626
- [M1] Google, Gemini Apps 活動紀錄 — https://support.google.com/gemini/answer/13278892?hl=en
- [M2] Google, Save info and reference past chats in Gemini Apps（摘）— https://support.google.com/gemini/answer/16413516
- [M3] Google, Gemini Enterprise 介面偏好 — https://support.google.com/g/answer/16547037?hl=en
- [M4] Google, Connected Apps（摘）— https://support.google.com/gemini/answer/13695044?hl=en
- [O1] Open WebUI, Default Interface Settings — https://docs.openwebui.com/features/administration/interface-defaults
- [O2] Open WebUI, Understanding Settings — https://docs.openwebui.com/getting-started/quick-start/settings.md
- [O3] Open WebUI, Memory & Personalization（摘）— https://docs.openwebui.com/features/chat-conversations/memory
- [O4] Open WebUI, Data Controls — https://docs.openwebui.com/features/chat-conversations/data-controls.md
- [L1] LibreChat, Personal Settings — https://www.librechat.ai/docs/features/settings
- [L2] LibreChat, interface 設定結構 — https://www.librechat.ai/docs/configuration/librechat_yaml/object_structure/interface
- [H1] LobeHub, Interface Appearance — https://lobehub.com/it/docs/usage/user-interface/appearance
- [H2] LobeHub, Share settings via URL（摘）— https://lobehub.com/docs/self-hosting/advanced/settings-url-share
- [J1] Jan, Settings — https://docs.jan.ai/desktop/settings
- [J2] Jan, 隱私與分析（摘）— https://jan.ai/docs/settings
- [N1] AnythingLLM, Chat modes 與 memories（摘）— https://docs.anythingllm.com/features/chat-modes
- [N2] simplified.guide（第三方）, AnythingLLM workspace model settings — https://www.simplified.guide/anythingllm/workspace-model-settings-tune
- [N3] AnythingLLM GitHub README（摘）— https://github.com/mintplex-labs/anything-llm
- [B1] Chatbox, Changelog — https://chatboxai.app/help-center/changelog
