## ADDED Requirements

### Requirement: 倉庫根目錄 .env 生效

gateway 與 `make doctor` MUST 讀取倉庫根目錄的 `.env`，不論啟動時工作目錄；優先序 MUST 為環境變數 > 工作目錄 `.env` > 根目錄 `.env` > 預設值。`.env.example` MUST NOT 含未註解的分類模型設定。

#### Scenario: 從 services/gateway 啟動
- **WHEN** 根目錄 `.env` 設 `HYBRID_GATEWAY_PORT` 且 gateway 以 `services/gateway` 為工作目錄啟動
- **THEN** gateway MUST 採用該值
