# 供應商控制契約差異草案（v0.2）

狀態：屬負責人 2026-12-09「一次全部做完 全部批准」預先批准範圍（以本卡提案定稿版為準）；評審使下列形狀實質變化時先報負責人。**基於 0.5.0（override-three-choices）之後**依序套用，不在本卡提案期改 `contracts/openapi.yaml`。依據：design D1、D2、D4、D6、D9。

## 精確差異

1. `info.version`：在套用時的版本上升一個 minor（緊接 override-three-choices 即 0.5.0→0.6.0；若其他設定頁卡先套用則順延）。抬頭補一行本卡批准註記（引負責人原話）。
2. 新端點：

```yaml
  /v1/provider-controls:
    get:
      summary: 雲端供應商啟停與連網搜尋開關（provider-controls）
      responses:
        "200":
          description: 目前設定；設定檔不存在時為出廠值（三家啟用、搜尋開）
          headers: { Cache-Control: { schema: { type: string, const: no-store } } }
          content: { application/json: { schema: { $ref: "#/components/schemas/ProviderControls" } } }
        "403": { $ref: "#/components/responses/OriginRejected" }
        "503": { $ref: "#/components/responses/ProviderControlsUnavailable" }
    put:
      summary: 全量覆寫；寫檔成功後才生效，對之後送出的請求生效
      requestBody:
        required: true
        content: { application/json: { schema: { $ref: "#/components/schemas/ProviderControls" } } }
      responses:
        "200":
          description: 已耐久保存的設定
          headers: { Cache-Control: { schema: { type: string, const: no-store } } }
          content: { application/json: { schema: { $ref: "#/components/schemas/ProviderControls" } } }
        "403": { $ref: "#/components/responses/OriginRejected" }
        "422": { $ref: "#/components/responses/ValidationError" }
        "503": { $ref: "#/components/responses/ProviderControlsUnavailable" }
```

3. 新 schema 與 response：

```yaml
    ProviderControls:
      type: object
      additionalProperties: false
      required: [web_search, providers]
      properties:
        web_search: { type: boolean, description: 開時雲端生成請求附該家官方搜尋工具 }
        providers:
          type: object
          additionalProperties: false
          required: [openai, gemini, anthropic]
          properties:
            openai: { type: boolean }
            gemini: { type: boolean }
            anthropic: { type: boolean }
```

```yaml
    ProviderControlsUnavailable:
      description: 設定檔存在但無法讀取或格式不合，或寫入失敗（PROVIDER_CONTROLS_UNAVAILABLE）；此時三家視為停用、搜尋視為關
      content: { application/json: { schema: { $ref: "#/components/schemas/ErrorBody" } } }
```

4. 下列三處列舉末尾各加 `PROVIDER_DISABLED`、`PROVIDER_CONTROLS_UNAVAILABLE`（錨以 0.4.0 檔為準，套用時依 0.5.0 後實際行號）：
   - `ErrorBody.code`：`contracts/openapi.yaml:1058`「- RULE_LIMIT」之後；
   - `ConversationTurn.properties.error_code` 的 `anyOf` 字串列舉：`contracts/openapi.yaml:1205`「error_code:」起，末項 `:1226`「- OVERRIDE_CONFIRMATION_REQUIRED」之後；
   - `ConversationTurn.allOf` 的 `status ∈ {failed, unknown}` 分支 `then.properties.error_code.enum`：`contracts/openapi.yaml:1264`「error_code:」起，末項 `:1284`「- OVERRIDE_CONFIRMATION_REQUIRED」之後。
   漏改後兩處任一處，失敗輪次的 `PROVIDER_DISABLED` 就會被契約驗證判為無效；`ops/tests/test_contract_schema.py` 加一筆 `status=failed, error_code=PROVIDER_DISABLED` 的輪次驗證。
5. 既有端點回應補：
   - `/v1/chat` 的 `409` description 補「所選雲端供應商已停用（PROVIDER_DISABLED），不分風險等級」；`503` 由 `$ref: VaultUnavailable` 改為行內 description「金鑰庫停用（VAULT_UNAVAILABLE）或供應商控制設定不可用（PROVIDER_CONTROLS_UNAVAILABLE）」，本體仍為 `ErrorBody`。
   - `/v1/providers/{provider}/models` 與 `/test` 的 `409` description 補 `PROVIDER_DISABLED`，`503` 補 `PROVIDER_CONTROLS_UNAVAILABLE`。
   - `/v1/conversations/{conversation_id}/chat` 的 description 補「雲端目標停用或控制設定不可用時，該輪以 `failed` 記錄對應錯誤碼；不自動改送，會話 target 照預約記為本輪所選，gateway 不另行回寫」。
6. `/v1/chat`、會話 chat 的 description 補：「連網搜尋開關為關時，雲端回答的 `sources` 恆為空陣列」。
7. 檔頭命名註解 N10（`contracts/openapi.yaml:22`「#   N10 /v1/chat 已判可出境但送不出去：409 KEY_NOT_CONFIGURED、503 VAULT_UNAVAILABLE、502 PROVIDER_ERROR；本體只含 code，不轉傳上游訊息」）補列：「409 PROVIDER_DISABLED、503 PROVIDER_CONTROLS_UNAVAILABLE（provider-controls，皆先於路由判定、零出境）」。

其餘欄位、`ChatRequest`、`ConversationChat`、`Target`、原因碼、路由不變量、`/v1/settings`（settings-risk-action 範圍）、`/v1/keys`、SQLite 結構均無差異。與 settings-risk-action 的差異無交集（本卡不碰 `/v1/settings` 與 `Settings` schema）。

## 預期回應

- 停用後：`POST /v1/chat`（`target.provider=openai`）→ 409 `{"code":"PROVIDER_DISABLED"}`。
- 設定檔損毀：`GET /v1/provider-controls` → 503 `{"code":"PROVIDER_CONTROLS_UNAVAILABLE"}`；雲端 `POST /v1/chat` → 同碼 503。
- PUT 缺鍵：422 `{"detail":[{"loc":["body","providers","gemini"],"type":"missing"}]}`。
