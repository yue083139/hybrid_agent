# Gemini／Claude 契約擴充草案（v0.1）

狀態：負責人2026-10-05原話「批准」；本文件保留批准草案，凍結契約已按四項差異同步。

## 精確差異

1. contracts/openapi.yaml 的 info.version 從 0.2.0 升為 0.3.0，抬頭說明新增 Gemini／Anthropic metadata 支援，批准註記只在收到明確裁定後更新。
2. GET /v1/providers/{provider}/models 與 POST /v1/providers/{provider}/test 的 path parameter schema，從 `{ type: string, enum: [openai] }` 改為 `{ $ref: "#/components/schemas/CloudProvider" }`。
3. ProviderModels.properties.provider 與 ProviderConnection.properties.provider，從 `{ type: string, const: openai }` 改為 `{ $ref: "#/components/schemas/CloudProvider" }`。CloudProvider 已定義為 openai／gemini／anthropic，保持原文。
4. models summary 改為「列出雲端供應商模型；清單不保證帳號可回答」，description 補 Gemini 僅列 generateContent 模型且去除 models/ 前綴。連線測試依然只代表金鑰可讀清單。

既有 model ID 約束、Cache-Control:no-store、body 禁止、錯誤碼、同源規則與 additionalProperties:false 保持。/v1/chat、金鑰端點、migration 均無差異。

## 預期回應

`GET /v1/providers/gemini/models` → `{"provider":"gemini","models":[{"id":"synthetic-model"}]}`。
`POST /v1/providers/anthropic/test`（空 body）→ `{"provider":"anthropic","connected":true}`。
未設金鑰 409 KEY_NOT_CONFIGURED、金鑰庫故障 503 VAULT_UNAVAILABLE、上游失敗 502 PROVIDER_ERROR；未知 provider 或 test 非空 body 422，不回顯輸入。

## 原樣對碼

`git grep -n 'enum: \[openai\]\|const: openai' -- :/contracts`：

```text
contracts/openapi.yaml:36:        - { name: provider, in: path, required: true, schema: { type: string, enum: [openai] } }
contracts/openapi.yaml:54:        - { name: provider, in: path, required: true, schema: { type: string, enum: [openai] } }
contracts/openapi.yaml:218:        provider: { type: string, const: openai }
contracts/openapi.yaml:232:        provider: { type: string, const: openai }
```

批准範圍：上列四項契約差異與相應接線實作；批准不代表真帳號驗收或合併終審通過。
