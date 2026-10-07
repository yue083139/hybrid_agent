# OpenAPI 契約增補草案（待批准）

版本：v0.2

狀態：未批准；不得據此修改 `contracts/openapi.yaml` 或前端欄位。

## 相容性決策

- `Target.reasoning_effort` 為可選；舊客戶端省略時維持現有供應商呼叫語意。
- `ProviderModel` 新增欄位只擴充成功回應；gateway 為唯一能力真相來源，web 不推論模型名稱。
- 不支援的模型／強度組合沿用 422 驗證錯誤；回應不得含模型輸入、上游本文或金鑰。

## Schema delta

```yaml
components:
  schemas:
    ReasoningEffort:
      type: string
      enum: [low, medium, high]
    ModelTier:
      type: string
      enum: [primary, other]
    Target:
      properties:
        reasoning_effort:
          anyOf:
            - $ref: "#/components/schemas/ReasoningEffort"
            - type: "null"
          default: null
          description: 省略或 null 維持既有語意；非 null 必須列在所選模型的支援集合
    ProviderModel:
      required: [id, tier, supported_reasoning_efforts, default_reasoning_effort]
      properties:
        tier: { $ref: "#/components/schemas/ModelTier" }
        supported_reasoning_efforts:
          type: array
          uniqueItems: true
          items: { $ref: "#/components/schemas/ReasoningEffort" }
        default_reasoning_effort:
          anyOf:
            - $ref: "#/components/schemas/ReasoningEffort"
            - type: "null"
```

## 策展回應

三個已驗證主力回傳 `tier: primary`、支援集合至少含 `medium`、預設為 `medium`。未策展模型回傳 `tier: other`、空支援集合及 null 預設；未另經能力驗證前不得宣稱支援任一強度。

## 驗收斷言

- 舊版 `{provider, model}` 請求仍通過 schema 並維持既有行為。
- 主力 `{provider, model, reasoning_effort: medium}` 通過；錯廠商、封存模型或不支援強度組合拒絕。
- 模型清單欄位完整且 `default_reasoning_effort` 必須屬於支援集合。
- 任何拒絕回應不回顯欄位值、上游錯誤或金鑰。
