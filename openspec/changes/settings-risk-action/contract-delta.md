# 高危處置可寫契約差異草案（v0.2）

狀態：負責人 2026-12-09「一次全部做完 全部批准」涵蓋本卡定稿版契約差異；定稿（提案輪評審收斂）後才改 `contracts/openapi.yaml`，抬頭補一行本卡批准註記（含原話）。依據：design D2、D3、D6。

**基準**：基於 override-three-choices 套用後的 0.5.0 之後。實作時依合入順序套用；若同批其他設定卡先改了 `Settings`，本差異以「加欄位」方式疊加，不覆蓋對方欄位，版本號取當時次版號加一。

## 精確差異

1. `info.version` 次版號加一（0.5.0 → 0.6.0；若已被他卡升過則再加一）。理由：`Settings` 新增必填回應欄位（嚴格驗證的舊用戶端會拒收；本倉前端 `parseSettings` 忽略多餘鍵，不受影響）與新端點。
2. `components.schemas.Settings`：`required` 加入 `high_risk_action_source`；`properties` 加入

```yaml
        high_risk_action_source:
          type: string
          enum: [DEFAULT, RUNTIME, ENV, FALLBACK]
          description: DEFAULT＝無環境變數也無設定檔；RUNTIME＝設定頁寫入；ENV＝環境變數鎖定，不可經 API 修改；FALLBACK＝設定檔讀不出或不合法，暫以 BLOCK 生效
```

   `high_risk_action` 加 `description: 高危且目標為雲端模型時的處置；目標為本地模型時一律本地回答`。
3. 新增 `components.schemas.SettingsUpdate`：

```yaml
    SettingsUpdate:
      type: object
      additionalProperties: false
      required: [high_risk_action]
      properties:
        high_risk_action: { type: string, enum: [LOCAL, BLOCK] }
```

4. `/v1/settings`：`get.summary` 改為「目前設定」；新增

```yaml
    patch:
      summary: 修改高危處置；只收本機同源 application/json，寫入耐久後才回成功
      requestBody:
        required: true
        content:
          application/json:
            schema: { $ref: "#/components/schemas/SettingsUpdate" }
      responses:
        "200":
          description: 更新後的設定
          content:
            application/json:
              schema: { $ref: "#/components/schemas/Settings" }
        "403": { $ref: "#/components/responses/OriginRejected" }
        "409": { description: 環境變數鎖定（SETTING_LOCKED）, content: { application/json: { schema: { $ref: "#/components/schemas/ErrorBody" } } } }
        "415": { description: Content-Type 不是 application/json（UNSUPPORTED_MEDIA_TYPE）, content: { application/json: { schema: { $ref: "#/components/schemas/ErrorBody" } } } }
        "422": { description: 本體不合法（不回顯輸入與未知鍵名） }
        "503": { description: 設定無法寫入（SETTINGS_UNAVAILABLE），生效值不變, content: { application/json: { schema: { $ref: "#/components/schemas/ErrorBody" } } } }
```

5. `components.schemas.ErrorBody.properties.code.enum` 末尾加入 `SETTING_LOCKED`、`SETTINGS_UNAVAILABLE`（409／503 回應的 `code`；批准範圍內的列舉補值，v0.2 依提案輪架構通道 M2 補）。
6. 抬頭註記區加一行：`# settings-risk-action：/v1/settings 新增 PATCH 與 high_risk_action_source，負責人 2026-12-09 原話「一次全部做完 全部批准」。`

## 不改

`/v1/chat`、會話端點、`ClassifyResponse.route` 列舉、`ReasonCode` 皆不改；`classifier_model` 維持唯讀。

## 驗證

`uv run --project services/gateway pytest ops/tests/test_contract_schema.py` 綠；`test_contract_schema` 補 `SettingsUpdate` 與 `PATCH /v1/settings` 回應碼集合的斷言，負例：刪掉 409 回應時須紅。以 `ErrorBody` schema 驗 `{"code":"SETTING_LOCKED"}` 與 `{"code":"SETTINGS_UNAVAILABLE"}` 必須通過（正例），驗 `{"code":"SETTING_LOCKED_X"}` 必須失敗（負例）。
