# hybrid_agent

本地／雲端混合 AI Agent 中介層：每一則請求先在本機判定是否含 PII、合約、公司機密或憑證等高危資訊，**安全的才送雲端大型語言模型**（OpenAI／Gemini／Claude），敏感的遮罩後送，高危的只在本機 Ollama 處理。

- **新成員從這裡開始**：[docs/onboarding.md](docs/onboarding.md)
- 開發工作流（人＋AI 協作）：[docs/workflow.md](docs/workflow.md)
- 總體設計：[docs/main-proposal.md](docs/main-proposal.md)
- 工程規範（分檔、評審、門禁）：[CLAUDE.md](CLAUDE.md)
- 進行中的卡：`openspec/changes/`

## 本機開發

需求：Python 3.12、[uv](https://docs.astral.sh/uv/)、Node 22（openspec CLI：`npm i -g @fission-ai/openspec`）、[Ollama](https://ollama.com/)、GNU make。

```bash
cp .env.example .env
make hooks      # 裝 pre-push 鉤子（拒推 main／dev）
uv sync --project services/gateway
make web-install # 安裝前端依賴
make dev        # 全棧熱更新入口 http://127.0.0.1:5173
make gate-pr    # PR 門禁
make help       # 全部目標
```

## 後端端點

以 `services/gateway/src/hybrid_gateway/app.py` 與 `api/` 下路由為準：

- 判定與對話：`POST /v1/classify`（只判定不回答）、`POST /v1/chat`（判定後經 `egress.dispatch()` 路由回答）。
- 會話：`/v1/conversations`（POST 新增、GET 列出）、`/v1/conversations/{conversation_id}`（GET 讀取、PATCH、DELETE）、`POST /v1/conversations/{conversation_id}/chat`。
- 供應商：`GET /v1/providers/{provider}/models`（列可用模型）、`POST /v1/providers/{provider}/test`（以已存金鑰測試連線），`provider` 為 `openai`／`gemini`／`anthropic`。
- 設定與金鑰：`GET /v1/settings`、`GET /v1/keys`、`PUT／DELETE /v1/keys/{provider}`。
- 探活：`/healthz`、`/readyz`。

API 金鑰以 Fernet 密文存於 OS 使用者本機資料根下的 `hybrid_agent/vault.db`（可由 `HYBRID_DATA_DIR`、`HYBRID_VAULT_PATH` 覆寫）；主密鑰預設由受信任 OS 金鑰圈保管，明確設定 `HYBRID_MASTER_KEY` 時優先使用，取不到有效主密鑰即回 503 `VAULT_UNAVAILABLE`。API 只回末四碼與設定狀態。

會話（標題、模型、訊息、風險與請求狀態）以獨立主密鑰整份加密後存於本機 Redis（預設 127.0.0.1:16379），重開頁面後可在「會話」頁續聊（送出前會重新判定最近完整輪次）。首次初始化、移轉與備份見 [安全儲存維運](docs/secure-storage-operations.md) 與 [持久會話維運](docs/history-operations.md)。

make dev 會在服務未啟動時以 OLLAMA_NO_CLOUD=1 啟動本機 Ollama；缺少設定模型時下載並預載，再驗證分類器。首次下載及預載較久；失敗不啟動 gateway。沿用的 Ollama 若雲端功能未停用，先退出 Ollama 應用程式再重試，詳見 [啟動任務卡](docs/cards/dev-ollama-startup.md)。

make dev 也會重建目前前端、確認持久會話 Redis（預設 16379 未啟動時透過 Docker Compose 啟動），並一起管理 gateway 與 Vite。開啟 http://127.0.0.1:5173，前端修改自動熱更新、後端 Python 修改自動重載；8000 的靜態入口只提供本次啟動重建的快照。首次安全儲存初始化仍依 [維運文件](docs/secure-storage-operations.md) 執行，啟動不自動生成或移轉主密鑰。任一服務故障即停止本次開發程序；Redis 與既有 Ollama 保留。若 8000／5173 已占用，先停止原服務；不用另外 make dev-web。

手動管理 Ollama 時，須依 [官方 FAQ](https://docs.ollama.com/faq) 設定 `OLLAMA_NO_CLOUD=1` 並重新啟動服務。gateway 在每次送內容前查證雲端已停用及模型為本地 GGUF，查證失敗即拒絕；舊版 Ollama 不支援查證時也會拒絕。`/healthz` 表示行程存活，`/readyz` 在模型預熱完成後才回 200。

## 路由與雲端回答

每則請求先在本機判定 SAFE／SENSITIVE／HIGH_RISK，再由 `egress.dispatch()` 依目標供應商路由：

- 目標為雲端（OpenAI／Gemini／Anthropic）且判定 SAFE：原文送出；SENSITIVE：送遮罩後文字，答案再還原占位符。須先設定該供應商金鑰，未設定回 409 `KEY_NOT_CONFIGURED`；供應商呼叫失敗回 502 `PROVIDER_ERROR`。雲端呼叫一律帶供應商的網頁搜尋工具（目前無關閉開關），供應商回傳來源時一併附上。
- 判定 HIGH_RISK：依高危處置設定（`LOCAL` 預設／`BLOCK`）改由本機 Ollama 回答或拒絕，不出境。可在設定頁修改並保存於本機資料目錄；環境變數 `HYBRID_HIGH_RISK_ACTION` 有設時優先並鎖定設定頁；設定檔讀不出或不合法時以 `BLOCK` 處理。
- 目標為 `ollama`：本機回答；判定 HIGH_RISK 且處置為 `BLOCK` 時仍拒絕，本機 Ollama 不可用時回拒絕（`LOCAL_UNAVAILABLE`）。

分類每段有 30 秒逾時；判定器逾時、故障或輸出無法解析一律轉 HIGH_RISK，請勿以延長逾時取代評估延遲門檻。本機 Ollama「回答」則不設生成時長限制（與分類逾時無關），連線、寫入仍各有 30 秒上限。

合成評估集與真本機 Ollama 門禁為 `make gate-eval`（`make gate` 包含它）；完整安全與延遲門檻尚未全部通過，已列 follow-up（[#16](https://github.com/yue083139/hybrid_agent/issues/16)），分類門禁收斂仍在進行中。
