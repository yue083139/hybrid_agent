# hybrid_agent

本地／雲端混合 AI Agent 中介層：每一則請求先在本機判定是否含 PII、合約、公司機密或憑證等高危資訊，**安全的才送雲端大型語言模型**（OpenAI／Gemini／Claude），敏感的遮罩後送，高危的只在本機 Ollama 處理。

- **新成員從這裡開始**：[docs/onboarding.md](docs/onboarding.md)
- 開發工作流（人＋AI 協作）：[docs/workflow.md](docs/workflow.md)
- 總體設計：[docs/main-proposal.md](docs/main-proposal.md)
- 工程規範（分檔、評審、門禁）：[CLAUDE.md](CLAUDE.md)
- 進行中的卡：`openspec/changes/`
- 報告：[期中素材](docs/reports/2026-10-13-midterm.md)、[期末簡報大綱](docs/reports/2026-12-final-outline.md)

## 功能一覽

- **會話與臨時對話**：「會話」加密保存在本機、重開可續聊；「臨時對話」只留在當前分頁，每則獨立判定。每個會話可分別選擇供應商（Ollama／OpenAI／Gemini／Claude）與模型；本機模型以下拉清單列出本機已下載且可用的模型，旁附「探索其他模型」連到 Ollama 模型庫。
- **判定與標示**：每則訊息顯示風險等級、命中類別與去向（送雲端／遮罩後出境／本地回答），訊息上以紅黃綠標出判定位置，懸停可看原因並改色存成規則。
- **被擋之後由使用者決定**：高危訊息可三選一——自動替換為占位符後送出、本機處理、原文照送（憑證仍遮罩），或改標記後重新送出（見下方「人工審閱出境與出境名單」）。
- **出境名單**：白名單放行、遮罩名單、黑名單，全域生效。
- **設定**：雲端金鑰加密保管（只顯示末四碼）與連線測試、停用個別雲端供應商與連網搜尋、高危預設處置、回答語言、自訂指示、會話保留期限、匯出與刪除全部、介面偏好與鍵盤快捷鍵（Ctrl／⌘＋/）。
- **其他**：編輯問題後重送、背景分頁回覆完成提示、本地回答的思考過程分欄收合。

## 本機開發

需求：Python 3.12、[uv](https://docs.astral.sh/uv/)、Node 24（與 CI 一致）、openspec CLI **釘 1.6.0**（`npm i -g @fission-ai/openspec@1.6.0`；版本不同時 `--strict` 判定會漂移，`make doctor` 會檢查）、[Ollama](https://ollama.com/)、GNU make 4.x（3.81 不認 `.SHELLFLAGS`，`pipefail` 會靜默失效）。

```bash
cp .env.example .env   # 舊版複製過的 .env：分類模型那行請註解掉，否則會被當成明示、不再依裝置推薦
make hooks      # 裝 pre-push 鉤子（拒推 main／dev）
make doctor     # 唯讀診斷 dev、gate-pr、gate-eval 的前置環境
uv sync --project services/gateway
make web-install # 安裝前端依賴
make dev        # 全棧熱更新入口 http://127.0.0.1:5173
make gate-pr    # PR 門禁
make help       # 全部目標
```

`make doctor` 分別列出 `dev`、`gate-pr`、`gate-eval` 三個工作流的前置狀態，有阻塞項時以非 0 結束；只做檢查，不安裝套件、不下載模型、不啟停服務。`make dev` 會先跑 `dev` 這一組檢查，不通過就不建置也不啟動服務。診斷通過不代表任何門禁通過。

## 後端端點

以 `services/gateway/src/hybrid_gateway/app.py` 與 `api/` 下路由為準：

- 判定與對話：`POST /v1/classify`（只判定不回答）、`POST /v1/chat`（判定後經 `egress.dispatch()` 路由回答）。
- 會話：`/v1/conversations`（POST 新增、GET 列出）、`/v1/conversations/{conversation_id}`（GET 讀取、PATCH、DELETE）、`POST /v1/conversations/{conversation_id}/chat`、`PATCH /v1/conversations/{conversation_id}/turns/{request_id}/marks`（事後改標記）。
- 會話資料控制：`GET／PUT /v1/conversations/retention`（保留期限）、`POST /v1/conversations/purge`（刪除全部）、`POST /v1/conversations/export`（匯出）。
- 供應商：`GET /v1/providers/{provider}/models`（列可用模型）、`POST /v1/providers/{provider}/test`（以已存金鑰測試連線），`provider` 為 `openai`／`gemini`／`anthropic`。
- 設定與金鑰：`GET／PATCH /v1/settings`、`GET /v1/keys`、`PUT／DELETE /v1/keys/{provider}`。
- 供應商與搜尋開關：`GET／PUT /v1/provider-controls`；自訂指示：`GET／PUT／DELETE /v1/custom-instructions`；裝置適配：`GET／PUT /v1/device-fit`。
- 回答語言：`GET／PUT /v1/answer-language`（`NONE`／`ZH_HANT`／`ZH_HANS`／`EN`，預設 `NONE`）。選定後由 `egress.dispatch()` 在送往雲端與本機的系統欄位附一句固定語言提示（在自訂指示之前）；這句不進風險判定，設定讀不出時視同 `NONE`。
- 本機模型清單：`GET /v1/local-models`，只列雲端功能已停用、本機 GGUF、具 completion 能力的 Ollama 模型；Ollama 雲端功能未停用時回 503。清單只是選項來源，送出前仍逐則做本機檢查。
- 出境名單：`GET /v1/rules`（列出）、`POST /v1/rules`（新增，`list` 為 `allow`／`mask`／`deny`）、`DELETE /v1/rules/{rule_id}`。
- 探活：`/healthz`、`/readyz`。

API 金鑰以 Fernet 密文存於 OS 使用者本機資料根下的 `hybrid_agent/vault.db`（可由 `HYBRID_DATA_DIR`、`HYBRID_VAULT_PATH` 覆寫）；主密鑰預設由受信任 OS 金鑰圈保管，明確設定 `HYBRID_MASTER_KEY` 時優先使用，取不到有效主密鑰即回 503 `VAULT_UNAVAILABLE`。API 只回末四碼與設定狀態。

會話（標題、模型、訊息、風險與請求狀態）以獨立主密鑰整份加密後存於本機 Redis（預設 127.0.0.1:16379），重開頁面後可在「會話」頁續聊（送出前會重新判定最近完整輪次）。首次初始化、移轉與備份見 [安全儲存維運](docs/secure-storage-operations.md) 與 [持久會話維運](docs/history-operations.md)。

make dev 會在服務未啟動時以 OLLAMA_NO_CLOUD=1 啟動本機 Ollama，接著依本機裝置量測已安裝的候選分類模型（`qwen3:8b`、`qwen3:4b`、`qwen3:1.7b`；量 VRAM 占用與熱機延遲，結果快取於 `.tmp/device-fit.json`），推薦「完全放進顯卡且不超過顯卡總量 × 預算比例（預設 40%）、熱機 ≤ 2 秒」者中最大的一個並印出；未明示 `HYBRID_OLLAMA_CLASSIFIER_MODEL` 時以推薦模型起棧，明示時照用（超出預算時提示）。不會為推薦而下載模型；沒有可用候選且設定模型未安裝時停止起棧，只有明示的模型未安裝時才下載。之後以選定模型預載（上下文 8192、閒置 10 分鐘卸載）並驗證分類器，gateway 與其重啟沿用同一模型。小模型準確度可能較低，被擋下的訊息仍可由你決定處置。首次下載及預載較久；失敗不啟動 gateway。沿用的 Ollama 若雲端功能未停用，先退出 Ollama 應用程式再重試，詳見 [啟動任務卡](docs/cards/dev-ollama-startup.md)。

make dev 也會重建目前前端、確認持久會話 Redis（預設 16379 未啟動時透過 Docker Compose 啟動），並一起管理 gateway 與 Vite。開啟 http://127.0.0.1:5173，前端修改自動熱更新、後端 Python 修改自動重載；8000 的靜態入口只提供本次啟動重建的快照。首次安全儲存初始化仍依 [維運文件](docs/secure-storage-operations.md) 執行，啟動不自動生成或移轉主密鑰。任一服務故障即停止本次開發程序；Redis 與既有 Ollama 保留。若 8000／5173 已占用，先停止原服務；不用另外 make dev-web。

手動管理 Ollama 時，須依 [官方 FAQ](https://docs.ollama.com/faq) 設定 `OLLAMA_NO_CLOUD=1` 並重新啟動服務。gateway 在每次送內容前查證雲端已停用及模型為本地 GGUF，查證失敗即拒絕；舊版 Ollama 不支援查證時也會拒絕。`/healthz` 表示行程存活，`/readyz` 在模型預熱完成後才回 200。

## 路由與雲端回答

每則請求先在本機判定 SAFE／SENSITIVE／HIGH_RISK，再由 `egress.dispatch()` 依目標供應商路由：

- 目標為雲端（OpenAI／Gemini／Anthropic）且判定 SAFE：原文送出；SENSITIVE：送遮罩後文字，答案再還原占位符。須先設定該供應商金鑰，未設定回 409 `KEY_NOT_CONFIGURED`；供應商呼叫失敗回 502 `PROVIDER_ERROR`。雲端呼叫預設帶供應商的網頁搜尋工具，可在設定頁「供應商」關閉（`/v1/provider-controls` 的 `web_search`）；供應商回傳來源時一併附上。
- 判定 HIGH_RISK 且未附有效人工覆寫（見下節）：依高危處置設定（`LOCAL` 預設／`BLOCK`）改由本機 Ollama 回答或拒絕，不出境。可在設定頁修改並保存於本機資料目錄；環境變數 `HYBRID_HIGH_RISK_ACTION` 有設時優先並鎖定設定頁；設定檔讀不出或不合法時以 `BLOCK` 處理。
- 目標為 `ollama`：一律本機回答，不受高危處置影響；本機 Ollama 不可用時回拒絕（`LOCAL_UNAVAILABLE`）。

分類每段有 30 秒逾時；判定器逾時、故障或輸出無法解析一律轉 HIGH_RISK，請勿以延長逾時取代評估延遲門檻。本機 Ollama「回答」則不設生成時長限制（與分類逾時無關），連線、寫入仍各有 30 秒上限。

合成評估集與真本機 Ollama 門禁為 `make gate-eval`（`make gate` 包含它），門檻見 `ops/gate_eval.py`。最近一次（2026-12-12，180 筆、qwen3:4b）：憑證與注入召回 1.00、安全誤判高危 0.094、短文 p95 2.04 秒、長文分段 p95 5.79 秒達標；高危召回 0.948（門檻 0.95）、遮罩後送雲端比例 0.77（門檻 0.80），以及長文、英文、遮罩殘留共 5 筆判得太鬆，尚未通過。分類收斂追蹤於 [#14](https://github.com/yue083139/hybrid_agent/issues/14)、[#15](https://github.com/yue083139/hybrid_agent/issues/15)、[#16](https://github.com/yue083139/hybrid_agent/issues/16)。

## 人工審閱出境與出境名單

判定結果附 `highlights`（碼位範圍，不含原文），前端以紅色表示導致整則判高危的位置（未覆寫時不出境）、黃色表示遮罩後出境、綠色表示放行。紅色的來源有規則層憑證、語意規則、注入特徵、模型判高危的分段、不出境名單與使用者標紅；覆寫後各來源的處理不同，見下方「覆寫時仍遮罩的部分」。

- **逐則標記**：送出前或被擋之後，可在訊息上選取文字標為遮罩、不出境或放行，隨 `marks` 一起送出。標紅使整則判 HIGH_RISK（`USER_BLOCK`）；放行片段不送憑證以外的偵測層，其餘文字照跑全鏈。
- **出境名單**：放行、遮罩、不出境三種字面量名單，以 `/v1/rules` 管理，在設定頁「出境名單」區塊編輯，或在標記後按「存成規則」。名單加密存於金鑰庫 `vault.db` 的 `exposure_rules` 表、全域生效，上限 500 條；放行名單不收憑證形狀的文字。金鑰庫存在但名單讀不出時，該則判 HIGH_RISK（`RULES_UNAVAILABLE`）。
- **人工覆寫（三選一）**：被判 HIGH_RISK 且目標為雲端時，前端提供「自動替換為占位符後送出」（預設；紅、黃、個資與憑證片段一律換成占位符）、「本機處理」（改由本機 Ollama 回答）與「原文照送（憑證仍遮罩）」三種處置。「原文照送」一律先以對話框確認；「自動替換為占位符後送出」只在含憑證、整則標紅、有未判定部分或本地模型未完成判定時先確認，其餘直接送出。改了標記則改按「依標記重新送出」。目標為 `ollama` 時不收覆寫（422）。請求帶 `override`，內含訊息與標記的 SHA-256、使用者確認過的原因碼與類別；gateway 重新判定後核對，不符回 409 `OVERRIDE_STALE`。類別含 `CREDENTIAL` 時須在對話框逐字輸入確認詞「我確認送出憑證」，缺少或不符回 422 `OVERRIDE_CONFIRMATION_REQUIRED`。
- **兩種雲端覆寫各遮什麼**（契約 `override.mode`）：`MASK_ALL`（自動替換為占位符後送出）把規則層憑證、個資、黃色片段、紅色片段與本次判定的其餘高危標示全部換成占位符，不再重判；`RAW`（原文照送）只遮規則層辨識出的憑證（放行不可扣除），個資、黃色與紅色片段都以原文出境。兩者的回答都在本機還原，回應原因碼為 `USER_OVERRIDE`。規則層認不得形狀的憑證在 `RAW` 下以原文出境；要確保某段只以占位符出境，請改選占位符送出。
- **零出境**：覆寫只在重新判定為 HIGH_RISK 時生效；核對不符時回上述錯誤，不發出對外請求；覆寫重算失敗時維持原 HIGH_RISK 決定。因此判定器故障（`CLASSIFIER_UNAVAILABLE`）又沒有有效覆寫時，該則照 HIGH_RISK 路由，不出境。覆寫事件寫入日誌，只記請求 id、原原因碼、類別與路由，不記原文、雜湊與確認詞。

## 本地回答的思考分欄

本機 Ollama 回答時不帶 `think` 參數，由 Ollama 把思考過程（`message.thinking`）與正文分開；回應以選填欄位 `thinking` 帶回，不支援思考的模型此欄為 null，只在 `route=LOCAL` 時可為字串，超過 32000 字由 gateway 截斷。前端在回答上方以預設收合的「思考過程」區塊顯示。思考過程隨會話存在本機加密歷史，但後續輪次的上下文只取正文，思考不進上下文、不出境，也不寫入日誌。
