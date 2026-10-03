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
make dev        # 起 gateway
make gate-pr    # PR 門禁
make help       # 全部目標
```
