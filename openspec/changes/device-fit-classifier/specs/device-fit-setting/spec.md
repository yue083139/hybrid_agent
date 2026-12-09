## ADDED Requirements

### Requirement: 顯卡預算比例設定

gateway MUST 提供 `GET`／`PUT /v1/device-fit`，欄位 `vram_budget_ratio` 為 0.1～0.9、0.05 的倍數；`PUT` 只收本機同源 `application/json`，寫入資料目錄 `settings/device-fit.json`（原子置換）成功後才回 200。`GET` MUST 回生效值與來源（`DEFAULT`＝無檔、`RUNTIME`＝設定頁寫入、`FALLBACK`＝檔讀不出或不合法而以 0.4 生效）。此值 MUST 只影響下次 `make dev` 的模型推薦，MUST NOT 影響風險判定、路由與出境。

#### Scenario: 寫入後重啟仍生效
- **WHEN** `PUT /v1/device-fit` 寫入 0.6 回 200，之後重啟 gateway
- **THEN** `GET /v1/device-fit` MUST 回 `vram_budget_ratio` 0.6、來源 `RUNTIME`

#### Scenario: 非法值
- **WHEN** `PUT` 本體 `vram_budget_ratio` 為 0.95 或 0.33
- **THEN** MUST 回 422，設定檔與生效值 MUST 不變

#### Scenario: 設定檔損毀
- **WHEN** `settings/device-fit.json` 內容不是合法 JSON
- **THEN** `GET` MUST 回 0.4、來源 `FALLBACK`

### Requirement: 設定頁顯示與修改顯卡預算比例

設定頁 MUST 在「本機模型」區顯示目前分類模型（`/v1/settings` 的 `classifier_model`）與顯卡預算比例滑桿（10%～90%，每格 5%），儲存後 MUST 顯示「下次 make dev 起服務時生效」；畫面 MUST 以伺服器回應為準，儲存失敗時回到伺服器值。

#### Scenario: 儲存成功
- **WHEN** 使用者把比例調到 50% 並儲存，伺服器回 200
- **THEN** 頁面 MUST 顯示 50% 與「下次 make dev 起服務時生效」
