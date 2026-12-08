# 自訂指示契約差異（v0.1）

狀態：負責人 2026-12-09「一次全部做完 全部批准」涵蓋本卡定稿版差異；提案輪評審若改動本檔，以定稿版為準。**基於 0.5.0（override-three-choices）之後**：本卡實作時 `contracts/openapi.yaml` 須已套用 override-three-choices 的差異；若屆時該卡未合入，先等它或與負責人另議順序，不得兩卡各自升同一個版本號。抬頭批准註記於套用時補一行，照錄上列原話。依據：design D1、D2、D4、D9、D10。

## 精確差異

1. `info.version` 由 0.5.0 升為 0.6.0（新增端點與選填回應欄位，對既有用戶端相容）。
2. 新路徑：

```yaml
  /v1/custom-instructions:
    get:
      summary: 讀取自訂指示與目前快取的判定摘要（不觸發判定）
      responses:
        "200":
          description: 已設定時回指示；verdict 在行程重啟後、下一次送出或寫入前為 null
          headers: { Cache-Control: { schema: { type: string, const: no-store } } }
          content: { application/json: { schema: { $ref: "#/components/schemas/CustomInstructions" } } }
        "404": { description: 未設定（INSTRUCTIONS_NOT_SET）, content: { application/json: { schema: { $ref: "#/components/schemas/ErrorBody" } } } }
        "403": { $ref: "#/components/responses/OriginRejected" }
        "503": { $ref: "#/components/responses/VaultUnavailable" }
    put:
      summary: 寫入自訂指示並當場判定；判定失敗仍寫入，verdict 為 HIGH_RISK
      requestBody:
        required: true
        content: { application/json: { schema: { $ref: "#/components/schemas/CustomInstructionsWrite" } } }
      responses:
        "200":
          description: 已加密寫入；回傳含判定摘要
          headers: { Cache-Control: { schema: { type: string, const: no-store } } }
          content: { application/json: { schema: { $ref: "#/components/schemas/CustomInstructions" } } }
        "403": { $ref: "#/components/responses/OriginRejected" }
        "415": { description: 非 application/json, content: { application/json: { schema: { $ref: "#/components/schemas/ErrorBody" } } } }
        "422": { description: 空白、超過 1500 字或未知欄位；本體不回顯（N9、N15）, content: { application/json: { schema: { $ref: "#/components/schemas/ValidationErrorBody" } } } }
        "503": { $ref: "#/components/responses/VaultUnavailable" }
    delete:
      summary: 刪除自訂指示並清空判定快取；未設定時同樣回 204
      responses:
        "204": { description: 已刪除 }
        "403": { $ref: "#/components/responses/OriginRejected" }
        "503": { $ref: "#/components/responses/VaultUnavailable" }
```

3. 新 schema：

```yaml
    CustomInstructionsWrite:
      type: object
      additionalProperties: false
      required: [text, enabled]
      properties:
        text: { type: string, minLength: 1, maxLength: 1500, pattern: '\S', description: 長度以 Unicode 碼位計（N12） }
        enabled: { type: boolean }
    CustomInstructions:
      type: object
      additionalProperties: false
      required: [text, enabled, updated_at, verdict]
      properties:
        text: { type: string, minLength: 1, maxLength: 1500 }
        enabled: { type: boolean }
        updated_at: { type: string, format: date-time }
        verdict:
          oneOf:
            - type: "null"
            - $ref: "#/components/schemas/InstructionsVerdict"
    InstructionsVerdict:
      type: object
      additionalProperties: false
      required: [level, reason_code, categories, spans, highlights]
      properties:
        level: { $ref: "#/components/schemas/Level" }
        reason_code: { $ref: "#/components/schemas/ReasonCode" }
        categories: { type: array, items: { $ref: "#/components/schemas/Category" } }
        spans: { type: array, items: { $ref: "#/components/schemas/Span" } }
        highlights: { type: array, items: { $ref: "#/components/schemas/Highlight" } }
    InstructionsStatus:
      type: string
      enum: [NONE, APPLIED, APPLIED_MASKED, WITHHELD]
      description: NONE＝未設定、停用或未呼叫模型；APPLIED＝原文附帶（雲端 SAFE 或任一本機回答）；APPLIED_MASKED＝遮罩後附帶雲端；WITHHELD＝判定為高危或判定失敗，未附帶雲端
```

4. `components.schemas.ChatResponse.properties` 加入（**不**加入 `required`，舊會話輪次結果缺此欄時讀作 `NONE`）：

```yaml
        instructions_status:
          $ref: "#/components/schemas/InstructionsStatus"
          default: NONE
```

   `ChatResponse.allOf` 追加兩條不變量：

```yaml
        - if: { properties: { route: { const: BLOCK } } }
          then: { properties: { instructions_status: { const: NONE } } }
        - if: { properties: { route: { const: LOCAL } } }
          then: { properties: { instructions_status: { enum: [NONE, APPLIED] } } }
```

5. 錯誤碼 `INSTRUCTIONS_NOT_SET` 加入 `components.schemas.ErrorBody.properties.code.enum`（`contracts/openapi.yaml:1039`「- VAULT_UNAVAILABLE」所在列舉）末尾。
6. 同源防線（`OriginGuard`）、`additionalProperties: false`、422 本體不回顯（N9、N15）、`KeyMediaGuard` 的 415 規則照既有口徑套用到新路徑。

## 非契約檔但屬「資料庫 migration」的差異（同受契約即法律）

7. 金鑰庫 `PRAGMA user_version` 1 → 2；新表 `custom_instructions (id TEXT PRIMARY KEY, ciphertext BLOB NOT NULL, updated_at TEXT NOT NULL)`，唯一合法列 `id='default'`；`ciphertext`＝Fernet(`{"version":1,"text":str,"enabled":bool}`)。版本白名單 `{0:[api_keys], 1:[api_keys, exposure_rules], 2:[api_keys, custom_instructions, exposure_rules]}`；升版前留 `vault.db.pre-v2`。

其餘欄位、原因碼、路由不變量、`/v1/chat` 與會話請求本體、`/v1/rules`、金鑰端點均無差異。

## 預期回應

- `PUT {"text":"回答一律使用繁體中文，語氣簡潔，先給結論再說明理由。","enabled":true}`（Ollama 可用）：`{"text":"…","enabled":true,"updated_at":"2026-12-09T…Z","verdict":{"level":"SAFE","reason_code":"CLEAN","categories":[],"spans":[],"highlights":[]}}`。
- 同上但 Ollama 不可用：`verdict.level=HIGH_RISK`、`reason_code=CLASSIFIER_UNAVAILABLE`；之後雲端回答的 `instructions_status=WITHHELD`。
- `PUT` 1501 字：422，`{"detail":[{"loc":["body","text"],"type":"string_too_long"}]}`。
