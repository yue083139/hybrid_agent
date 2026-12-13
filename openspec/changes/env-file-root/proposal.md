# 倉庫根目錄 .env 一律讀到 v0.1

檔位：B（設定解析；使用者可感知：`.env` 內的設定開始生效）；主人：@yue083139；狀態：提案＋實作 v0.1，未派評審。
疊在 `fix/ops-dx`（C 檔）之上。
1. 選「`Settings` 的 `env_file` 改為（倉庫根 `.env`, 工作目錄 `.env`），後者優先、環境變數再優先」／代價是開發機根 `.env` 會影響直接從其他目錄起的 gateway／可被「從 `services/gateway` 啟動時讀不到根 `.env`」證偽。
2. 選「`.env.example` 的分類模型、Ollama URL、Redis 埠全改註解」：複製範例檔不得讓模型變成『明示』而關掉 device-fit 推薦（`dev.py`「explicit = … in model_fields_set」）／可被「範例檔有未註解的 `HYBRID_OLLAMA_CLASSIFIER_MODEL=`」證偽（`test_example_does_not_pin_classifier_model`）。
3. 選「`make doctor` 與 gateway 同序讀值（環境變數 > 根 `.env` > 預設）」，否則 doctor 檢查的埠／URL 會與 gateway 實際用的不同／可被 `test_env_value_reads_root_dotenv_after_environment` 證偽。
4. 單元測試以 conftest 關掉 `env_file`，開發機 `.env` 不滲入。
矩陣落點：M-202。

## Why
harness 對抗分析（2026-12-13）實錄：`config.py` 的 `env_file=".env"` 以工作目錄解析；`Makefile` 的 `dev` 為 `cd services/gateway && uv run python ../../ops/dev.py`，uvicorn 亦以 `services/gateway` 為 cwd，因此 README 與 onboarding 的 `cp .env.example .env` 從未生效。

## 產品現在要不要
要：README 第一步就是 `cp .env.example .env`，使用者照做卻無效且無任何提示。成本：無依賴、無契約變更。

## 遷移（評審 m-1）
修正前已照舊範本複製 `.env` 者，根目錄 `.env` 有未註解的 `HYBRID_OLLAMA_CLASSIFIER_MODEL=qwen3:4b`；修正前從未被讀到、實際走裝置推薦，修正後會被當成明示而固定 4b。要沿用裝置推薦，請把該行註解掉（README 已註明）。

## 有意不改
- `ops/gate_eval.py` 寫死 `--model qwen3:4b`、不讀設定：改它等於改門禁所用分類模型，屬 S 檔，列 followup（主人 @yue083139）。
