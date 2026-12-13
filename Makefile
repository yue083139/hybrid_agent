# hybrid_agent 門禁與常用指令。認綠判據見 docs/discipline-precedents.md「都綠否的三條認綠判據」。
SHELL := bash
# 系統 Python 只跑不需依賴的 doctor 與探針；Windows 多半只有 python，Debian/Ubuntu 多半只有 python3。
PYTHON ?= $(shell command -v python >/dev/null 2>&1 && echo python || echo python3)
.SHELLFLAGS := -eu -o pipefail -c
export PYTHONUTF8 := 1
GW := uv run --project services/gateway
WEB := npm --prefix apps/web

.PHONY: help hooks doctor dev dev-web web-install test lint gate-zh-hant gate-secrets gate-openspec gate-agents gate-docs gate-pr gate gate-eval probe-ollama sync-agents review-codex codex-venv

help: ## 列出所有目標
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  %-16s %s\n",$$1,$$2}'

hooks: ## 安裝本機 git 鉤子（pre-push 拒推 main／dev）；clone 後執行一次
	git config core.hooksPath .githooks
	@echo "core.hooksPath=$$(git config core.hooksPath)"

doctor: ## 唯讀診斷 dev、gate-pr、gate-eval 工作流前置
	$(PYTHON) ops/doctor.py

dev: ## 重建前端、備妥 Redis／Ollama，再起全棧熱更新（http://127.0.0.1:5173）
	$(PYTHON) ops/doctor.py dev
	cd services/gateway && uv run python ../../ops/dev.py

dev-web: ## 單獨起 Vite（供手動啟動 gateway 使用；make dev 已包含）
	$(WEB) run dev

web-install: ## 依 package-lock.json 安裝前端依賴（clone 後與 CI 執行）
	$(WEB) ci --no-fund --no-audit

test: ## 全部單元測試（gateway＋門禁腳本負例＋前端 vitest），認末行「N passed」與 vitest「Tests … passed」
	cd services/gateway && uv run pytest -q -m "not live"
	$(GW) pytest -q ops/tests
	$(WEB) test

lint: ## ruff＋前端 ESLint 與型別檢查
	cd services/gateway && uv run ruff check .
	$(GW) ruff check ops
	$(WEB) run lint
	$(WEB) run typecheck

gate-zh-hant: ## 倉內不得含簡體專用字
	$(GW) python ops/gate_zh_hant.py .

gate-secrets: ## 倉內不得含真憑證形狀
	$(GW) python ops/gate_secrets.py .

gate-openspec: ## openspec 卡與規格嚴格驗證
	openspec validate --all --strict --no-interactive

gate-agents: ## Codex 規範（AGENTS.md 等）與 CLAUDE.md 同步，手改或漏產生即紅
	$(GW) python ops/sync_agents.py --check .

sync-agents: ## 由 CLAUDE.md 與 .claude/skills 重新產生 Codex 規範；改 CLAUDE.md 後必跑
	$(GW) python ops/sync_agents.py --write .

CODEX ?= codex
codex-venv: ## Windows：讓 gateway venv 在 Codex 沙箱內可用（uv 管理的 Python＋複製模式安裝；review-codex 預檢不過時執行）
	cd services/gateway && uv venv --python-preference only-managed --python 3.12 --allow-existing .venv && UV_LINK_MODE=copy uv sync --reinstall

review-codex: ## 以 Codex 隔離會話評審（一次性 worktree 副本）：make review-codex CHANNEL=red|arch DISPATCH=<派單檔> [DIR=<工作樹>] [CODEX=<執行檔>]
	$(GW) python ops/review_codex.py $(CHANNEL) $(DISPATCH) $(or $(DIR),.) --codex "$(CODEX)"

gate-docs: gate-zh-hant gate-secrets gate-openspec gate-agents ## 純文件批的門禁

gate-pr: lint test gate-docs ## PR 門禁（B/C 檔）

gate-eval: ## 合成評估集與真本機 Ollama（須停用雲端）；逐條核對 risk-gate-mvp D6 門檻
	$(GW) python ops/gate_eval.py

gate: gate-pr gate-eval ## 全量門禁（含評估集與真本機 Ollama）

probe-ollama: ## 本機 Ollama 分類探針（需 ollama serve），MODEL=qwen3:4b
	$(PYTHON) probes/ollama_classify_probe.py $(or $(MODEL),qwen3:4b)
