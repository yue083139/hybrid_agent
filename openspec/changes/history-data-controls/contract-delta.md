# 契約差異：會話資料控制

版本：v0.3

v0.3：HTTP 契約無變更；遮罩版輸出範圍收窄（CLOUD_MASKED 輪 message 亦為 null、withheld=true）屬既有 schema 內的語意，見 design D8。

v0.2 變更：PurgeResult.deleted 取消上限；purge 只回 HISTORY_UNAVAILABLE；MaskedExportConversation 的輪次移除 answer 欄位（遮罩版不輸出助手回答）。

基準：`contracts/openapi.yaml` info.version **0.5.0（override-three-choices 套用之後）**；本卡不改 `contracts/openapi.yaml` 本體。實作時依合入順序套用，info.version 再升一個 minor（實際號依套用時前一張卡決定）。批准範圍見 proposal 首屏。

## 共通

- 三條新路徑皆在 `/v1/conversations` 前綴下，沿用 HistoryGuard：迴環 Host／Origin 檢查、`Cache-Control: no-store`、固定錯誤本體 `{code}`。HistoryGuard 的 `application/json` 檢查擴及 PUT。
- 路由註冊須在 `/{conversation_id}` 之前。所有物件 `additionalProperties: false`。

## 新增路徑

| 路徑 | 請求 | 成功 | 錯誤 |
|---|---|---|---|
| GET /v1/conversations/retention | 無 | 200 `RetentionSettings` | 503 HISTORY_UNAVAILABLE／HISTORY_KEY_UNAVAILABLE／HISTORY_CORRUPT |
| PUT /v1/conversations/retention | `RetentionUpdate` | 200 `RetentionSettings` | 409 REVISION_CONFLICT；422 HISTORY_CONFIRMATION_REQUIRED；503 同上 |
| POST /v1/conversations/purge | `PurgeRequest` | 200 `PurgeResult` | 422 HISTORY_CONFIRMATION_REQUIRED；503 HISTORY_UNAVAILABLE（只依賴 Redis 可用，不受金鑰、設定鍵或備份錯誤影響） |
| POST /v1/conversations/export | `ExportRequest` | 200 `HistoryExport`（`Content-Disposition: attachment`） | 422 HISTORY_CONFIRMATION_REQUIRED；503 同上 |

## 新增 schema

```yaml
RetentionDays:
  oneOf: [{ type: "null" }, { type: integer, enum: [30, 90, 365] }]
RetentionSettings:
  required: [retention_days, revision, last_sweep]
  properties:
    retention_days: { $ref: RetentionDays }
    revision: { type: integer, minimum: 0 }
    last_sweep:
      required: [status, at, deleted, compacted]
      properties:
        status: { enum: [never, ok, failed] }
        at: { type: [string, "null"], format: date-time }
        deleted: { type: integer, minimum: 0 }
        compacted: { type: boolean }
RetentionUpdate:
  required: [retention_days, expected_revision]
  properties:
    retention_days: { $ref: RetentionDays }
    expected_revision: { type: integer, minimum: 0 }
    acknowledge_deletion: { const: true }   # 縮短期限（含不限→有限）時必填
PurgeRequest:
  required: [confirmation]
  properties:
    confirmation: { const: DELETE_ALL_CONVERSATIONS }
PurgeResult:
  required: [deleted, compacted, backups]
  properties:
    deleted: { type: integer, minimum: 0 }   # 不設上限，如實回報
    compacted: { type: boolean }
    backups: { enum: [ok, failed, none] }
ExportRequest:
  required: [mode]
  properties:
    mode: { enum: [masked, original] }
    confirm_plaintext: { const: true }      # mode=original 時必填
HistoryExport:
  required: [format, version, mode, exported_at, conversations]
  properties:
    format: { const: hybrid_agent.history-export }
    version: { const: 1 }
    mode: { enum: [masked, original] }
    exported_at: { type: string, format: date-time }
    conversations:
      type: array
      maxItems: 128
      items:
        oneOf:
          - $ref: Conversation            # mode=original：完整已存會話，不含內部 reservation
          - $ref: MaskedExportConversation
MaskedExportConversation:
  required: [id, title, target, created_at, updated_at, turns]
  properties:
    id: { $ref: UUID }
    title: { type: string }               # 非「新對話 n」者為「〔已略標題〕」
    target: { $ref: Target }
    created_at: { type: string, format: date-time }
    updated_at: { type: string, format: date-time }
    turns:
      type: array
      maxItems: 100
      items:
        required: [request_id, created_at, status, level, route, reason_code, categories, withheld, message]
        properties:
          request_id: { $ref: UUID }
          created_at: { type: string, format: date-time }
          status: { enum: [pending, completed, failed, unknown] }
          level: { oneOf: [{ $ref: Level }, { type: "null" }] }
          route: { oneOf: [{ $ref: Route }, { type: "null" }] }
          reason_code: { oneOf: [{ $ref: Reason }, { type: "null" }] }
          categories: { type: array, items: { $ref: Category } }
          withheld: { type: boolean }
          message: { type: [string, "null"] }   # withheld=true 時為 null；不提供 answer／thinking 欄位
```

## ErrorCode 增補

- `HISTORY_CONFIRMATION_REQUIRED`（422）：確認字、`acknowledge_deletion` 或 `confirm_plaintext` 缺漏或不符。同步加入 `conversation_models.ErrorCode`、`history_errors.STATUS`。

## 不變

- `DELETE /v1/conversations/{conversation_id}` 語意不變；`/v1/chat` 單則語意不變；`ConversationTurn`、`ChatResponse` schema 不變。
- 到期會話對既有端點表現為既有的 `CONVERSATION_NOT_FOUND`（404）或不列出，不新增錯誤碼。
