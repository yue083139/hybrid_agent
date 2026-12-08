# 自訂指示契約差異（v0.2）

修訂紀錄：v0.2 依提案輪評審——版本號改為相對寫法（m4）；刪除「LOCAL ⇒ NONE／APPLIED」不變量（M1：本機回答與雲端同口徑）；新增 `GET /v1/vault/backups`（M3）；`InstructionsStatus` 說明改寫。

狀態：負責人 2026-12-09「一次全部做完 全部批准」涵蓋本卡定稿版差異；提案輪評審若改動本檔，以定稿版為準。**基於 0.5.0（override-three-choices）之後**：本卡實作時 `contracts/openapi.yaml` 須已套用 override-three-choices 的差異；若屆時該卡未合入，先等它或與負責人另議順序，不得兩卡各自升同一個版本號。抬頭批准註記於套用時補一行，照錄上列原話。依據：design D1、D2、D4、D9、D10。

## 精確差異

1. `info.version` 於套用時升一個 minor：緊接 override-three-choices 的 0.5.0 即為 0.6.0；若其他卡先於本卡套用契約，則在當時版本上順延一個 minor（新增端點與選填回應欄位，對既有用戶端相容）。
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
  /v1/vault/backups:
    get:
      summary: 列出金鑰庫升版備份（只檔名與建立時間）；刪除只經本機指令 storage_ops delete-vault-backup
      responses:
        "200":
          description: 備份清單；無備份時為空陣列
          headers: { Cache-Control: { schema: { type: string, const: no-store } } }
          content: { application/json: { schema: { $ref: "#/components/schemas/VaultBackupList" } } }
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
      description: 由 gateway 在最終路由定下後算出；雲端與本機回答同口徑。NONE＝未設定、停用或未呼叫任何模型（含本地不可用）；APPLIED＝原文附帶；APPLIED_MASKED＝遮罩後附帶（含標記遮罩命中）；WITHHELD＝判定為高危、判定失敗或命中不出境標記，未附帶
    VaultBackupList:
      type: object
      additionalProperties: false
      required: [backups]
      properties:
        backups:
          type: array
          maxItems: 50
          items:
            type: object
            additionalProperties: false
            required: [name, created_at]
            properties:
              name: { type: string, pattern: '^vault\.db\.pre-v2-[0-9]{8}T[0-9]{6}Z$' }
              created_at: { type: string, format: date-time }
```

4. `components.schemas.ChatResponse.properties` 加入（**不**加入 `required`，舊會話輪次結果缺此欄時讀作 `NONE`）：

```yaml
        instructions_status:
          $ref: "#/components/schemas/InstructionsStatus"
          default: NONE
```

   `ChatResponse.allOf` 追加一條不變量：

```yaml
        - if: { properties: { route: { const: BLOCK } } }
          then: { properties: { instructions_status: { const: NONE } } }
```

5. 錯誤碼 `INSTRUCTIONS_NOT_SET` 加入 `components.schemas.ErrorBody.properties.code.enum`（`contracts/openapi.yaml:1039`「- VAULT_UNAVAILABLE」所在列舉）末尾。
6. 同源防線（`OriginGuard`）、`additionalProperties: false`、422 本體不回顯（N9、N15）、`KeyMediaGuard` 的 415 規則照既有口徑套用到新路徑。

## 非契約檔但屬「資料庫 migration」的差異（同受契約即法律）

7. 金鑰庫 `PRAGMA user_version` 1 → 2，升版前留 `vault.db.pre-v2-<UTC YYYYMMDDTHHMMSSZ>`（每次新建、不沿用）；新表 `custom_instructions (id TEXT PRIMARY KEY, ciphertext BLOB NOT NULL, updated_at TEXT NOT NULL)`，唯一合法列 `id='default'`；`ciphertext`＝Fernet(`{"version":1,"text":str,"enabled":bool}`)。版本白名單 `{0:[api_keys], 1:[api_keys, exposure_rules], 2:[api_keys, custom_instructions, exposure_rules]}`。
8. 本機指令（非 HTTP 契約）：`storage_ops delete-vault-backup --name <檔名>`；`storage_ops migrate-vault` 不搬 `pre-v2` 備份並列出其檔名。

其餘欄位、原因碼、路由不變量、`/v1/chat` 與會話請求本體、`/v1/rules`、金鑰端點均無差異。

## 預期回應

- `PUT {"text":"回答一律使用繁體中文，語氣簡潔，先給結論再說明理由。","enabled":true}`（Ollama 可用）：`{"text":"…","enabled":true,"updated_at":"2026-12-09T…Z","verdict":{"level":"SAFE","reason_code":"CLEAN","categories":[],"spans":[],"highlights":[]}}`。
- 同上但 Ollama 不可用：`verdict.level=HIGH_RISK`、`reason_code=CLASSIFIER_UNAVAILABLE`；之後每則回答的 `instructions_status=WITHHELD`，直到判定器恢復後下一則重判（失敗結果不入快取）。
- `PUT` 1501 字：422，`{"detail":[{"loc":["body","text"],"type":"string_too_long"}]}`。
