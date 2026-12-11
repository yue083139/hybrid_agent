# 契約差異：local-model-picker v0.1

狀態：負責人 2026-12-11 原話「批准」，已批准。依據：負責人 2026-12-11 原話「在會話模型裡把ollama可用有下載的模型列成一個下拉清單而不是讓我用打字的」。

1. `info.version` 0.10.0 → 0.11.0；抬頭補一行「# local-model-picker：新增 /v1/local-models（GET）、LocalModels／LocalModel schema、ErrorBody 加 LOCAL_MODELS_UNAVAILABLE（v0.11.0），負責人 2026-12-11 原話『批准』」。
2. 新端點 `/v1/local-models`：
   - `get`：summary「列出本機可用的 Ollama 模型（雲端功能停用、本機 GGUF、具 completion 能力、ID 符合 N13）；只讀模型資訊，不載入模型；清單不是放行依據，送出時仍逐則檢查」；200 `LocalModels`（`Cache-Control: no-store`）；403 `OriginRejected`；503 `LOCAL_MODELS_UNAVAILABLE`（僅三種情形：`/api/status` 或 `/api/tags` 失敗或回應形狀不符、雲端功能未停用、整體逾時 15 秒；單一模型 `/api/show` 失敗只剔除該項，不回 503）。
3. 新 schema：
   ```yaml
   LocalModels:
     type: object
     additionalProperties: false
     required: [models]
     properties:
       models:
         type: array
         maxItems: 64
         items: { $ref: "#/components/schemas/LocalModel" }
   LocalModel:
     type: object
     additionalProperties: false
     required: [id, parameter_size]
     properties:
       id: { type: string, pattern: '^[A-Za-z0-9._:-]{1,128}$' }
       parameter_size:
         anyOf:
           - { type: string, maxLength: 16 }
           - { type: "null" }
   ```
4. `ErrorBody.code` 列舉加 `LOCAL_MODELS_UNAVAILABLE`。其餘 schema、端點不改。
