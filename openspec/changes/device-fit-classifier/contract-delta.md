# 契約差異：device-fit-classifier v0.2

狀態：負責人 2026-12-09 原話「契約批准，上限照你傾向的做」，已批准。依據：負責人 2026-12-09 原話「顯卡預算比例放進設定頁 接受漏判(不能用就沒用)」。

1. `info.version` 0.9.0 → 0.10.0；抬頭補一行「# device-fit-classifier：新增 /v1/device-fit（GET／PUT）、DeviceFit／DeviceFitUpdate schema（v0.10.0），負責人 2026-12-09 原話『契約批准，上限照你傾向的做』」。
2. 新端點 `/v1/device-fit`：
   - `get`：summary「下次 make dev 模型推薦所用的顯卡預算比例」；200 `DeviceFit`（`Cache-Control: no-store`）；403 `OriginRejected`。
   - `put`：summary「全量覆寫；只收本機同源 application/json，寫入耐久後才回成功；只影響下次 make dev 的模型推薦，不影響風險判定與出境」；requestBody `DeviceFitUpdate`；200 `DeviceFit`；403 `OriginRejected`；415 `UNSUPPORTED_MEDIA_TYPE`；422 本體不合法（不回顯輸入與未知鍵名）；503 `SETTINGS_UNAVAILABLE`（生效值不變）。
3. 新 schema：
   ```yaml
   DeviceFit:
     type: object
     additionalProperties: false
     required: [vram_budget_ratio, source]
     properties:
       vram_budget_ratio: { type: number, minimum: 0.1, maximum: 0.9, multipleOf: 0.05 }
       source: { type: string, enum: [DEFAULT, RUNTIME, FALLBACK], description: DEFAULT＝無設定檔（0.4）；RUNTIME＝設定頁寫入；FALLBACK＝設定檔讀不出或不合法，以 0.4 生效 }
   DeviceFitUpdate:
     type: object
     additionalProperties: false
     required: [vram_budget_ratio]
     properties:
       vram_budget_ratio: { type: number, minimum: 0.1, maximum: 0.9, multipleOf: 0.05 }
   ```
4. 既有 schema、錯誤碼列舉不改（沿用 `SETTINGS_UNAVAILABLE`、`UNSUPPORTED_MEDIA_TYPE`）。
