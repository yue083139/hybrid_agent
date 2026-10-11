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

已實作 `/v1/classify`、`/v1/chat`、`/v1/settings` 與 `/v1/keys`（GET／PUT／DELETE）。金鑰以 Fernet 密文放在 `data/vault.db`，主密鑰預設使用受信任 OS 金鑰圈；無可用後端時可用 `HYBRID_MASTER_KEY` 提供 Fernet 主密鑰，否則金鑰端點回 503。API 只回末四碼與設定狀態。

make dev 會在服務未啟動時以 OLLAMA_NO_CLOUD=1 啟動本機 Ollama；缺少設定模型時下載並預載，再驗證分類器。首次下載及預載較久；失敗不啟動 gateway。沿用的 Ollama 若雲端功能未停用，先退出 Ollama 應用程式再重試，詳見 [啟動任務卡](docs/cards/dev-ollama-startup.md)。

make dev 也會重建目前前端、確認持久會話 Redis（預設 16379 未啟動時透過 Docker Compose 啟動），並一起管理 gateway 與 Vite。開啟 http://127.0.0.1:5173，前端修改自動熱更新、後端 Python 修改自動重載；8000 的靜態入口只提供本次啟動重建的快照。首次安全儲存初始化仍依 [維運文件](docs/secure-storage-operations.md) 執行，啟動不自動生成或移轉主密鑰。任一服務故障即停止本次開發程序；Redis 與既有 Ollama 保留。若 8000／5173 已占用，先停止原服務；不用另外 make dev-web。

手動管理 Ollama 時，須依 [官方 FAQ](https://docs.ollama.com/faq) 設定 `OLLAMA_NO_CLOUD=1` 並重新啟動服務。gateway 在每次送內容前查證雲端已停用及模型為本地 GGUF，查證失敗即拒絕；舊版 Ollama 不支援查證時也會拒絕。`/healthz` 表示行程存活，`/readyz` 在模型預熱完成後才回 200。

雲端供應商轉接器與完整評估集仍在各自的卡實作；本批可管理金鑰及走本地對話，尚未開放真雲端回答。30 秒分類逾時會轉高危，請勿以延長逾時取代評估延遲門檻。
