# 契約差異：answer-language v0.2

狀態：負責人 2026-12-13 於對話中選「批准」，已批准；預設值裁「不指定（NONE）」；全量門禁裁「跳過 gate-eval」（只跑 gate-pr，都綠否標 gate-eval 未跑）。依據：負責人 2026-12-13 原話（見 proposal）。

1. `info.version` 0.11.0 → 0.12.0；抬頭補一行「# answer-language：新增 /v1/answer-language（GET／PUT）、AnswerLanguage／AnswerLanguageWrite schema（v0.12.0）」。
2. 新端點 `/v1/answer-language`：
   - `get`：summary「偏好回答語言；gateway 依列舉附帶固定系統提示句，句子不經 API 揭露」；200 `AnswerLanguage`（`Cache-Control: no-store`）；403 `OriginRejected`。
   - `put`：summary「全量覆寫；只收本機同源 application/json，寫入耐久後才回成功」；請求 `AnswerLanguageWrite`；200 `AnswerLanguage`；403；415 `UNSUPPORTED_MEDIA_TYPE`；422 本體不合法（不回顯輸入與未知鍵名）；503 `SETTINGS_UNAVAILABLE`，生效值不變。
3. 新 schema：
   ```yaml
   AnswerLanguage:
     type: object
     additionalProperties: false
     required: [language, source]
     properties:
       language: { type: string, enum: [NONE, ZH_HANT, ZH_HANS, EN] }
       source: { type: string, enum: [DEFAULT, RUNTIME, FALLBACK], description: DEFAULT＝未曾設定；RUNTIME＝設定頁寫入；FALLBACK＝設定檔讀不出或不合法，暫以 NONE 生效 }
   AnswerLanguageWrite:
     type: object
     additionalProperties: false
     required: [language]
     properties:
       language: { type: string, enum: [NONE, ZH_HANT, ZH_HANS, EN] }
   ```
4. `ErrorBody.code` 不新增（沿用 `SETTINGS_UNAVAILABLE`、`UNSUPPORTED_MEDIA_TYPE`）。`ChatResponse`、`instructions_status` 不改。其餘 schema、端點不改。
