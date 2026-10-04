# hybrid_agent 門禁與常用指令。認綠判據見 docs/discipline-precedents.md「都綠否的三條認綠判據」。
SHELL := bash
.SHELLFLAGS := -eu -o pipefail -c
export PYTHONUTF8 := 1
GW := uv run --project services/gateway
WEB := npm --prefix apps/web

.PHONY: help hooks dev dev-web web-install test lint gate-zh-hant gate-secrets gate-openspec gate-docs gate-pr gate probe-ollama

help: ## 列出所有目標
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  %-16s %s\n",$$1,$$2}'

hooks: ## 安裝本機 git 鉤子（pre-push 拒推 main／dev）；clone 後執行一次
	git config core.hooksPath .githooks
	@echo "core.hooksPath=$$(git config core.hooksPath)"

dev: ## 起 gateway（http://127.0.0.1:8000）
	cd services/gateway && uv run uvicorn hybrid_gateway.app:app --reload --host 127.0.0.1 --port 8000

dev-web: ## 起前端開發伺服器（Vite 代理 /v1 到 gateway，需先 make dev）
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

gate-docs: gate-zh-hant gate-secrets gate-openspec ## 純文件批的門禁

gate-pr: lint test gate-docs ## PR 門禁（B/C 檔）

gate: gate-pr ## 全量門禁（目前等同 gate-pr；評估集與 Ollama 真棧由 risk-gate-mvp 卡加入）

probe-ollama: ## 本機 Ollama 分類探針（需 ollama serve），MODEL=qwen3:14b
	python probes/ollama_classify_probe.py $(or $(MODEL),qwen3:14b)
