# 覆寫三選一與會話標示契約差異草案（v0.1）

狀態：待負責人批准。批准前不改 `contracts/openapi.yaml`（契約即法律）；批准後依下列差異同步，抬頭補一行本卡批准註記（收到裁定原話後才寫）。依據：design D1、D3、D4、D10、UI4。

## 精確差異

1. `info.version` 由 0.4.0 升為 0.5.0（`Override` 新增必填欄位，對舊用戶端不相容）。
2. `components.schemas.Override`：`required` 加入 `mode`；`properties` 加入

```yaml
        mode:
          type: string
          enum: [RAW, MASK_ALL]
          description: RAW＝只遮規則層憑證、其餘原文出境；MASK_ALL＝所有 BLOCK 標示、黃色、個資與憑證遮罩後出境，不再重判
```

   `description` 改為「人工覆寫；只在重新判定為 HIGH_RISK 時生效，不保存；目標為本地模型時回 422」。
3. `components.schemas.Span.properties.type.enum` 末尾加入 `BLOCK_MASKED`（`MASK_ALL` 下由 BLOCK 標示轉成的遮罩片段）。
4. `components.schemas.Highlight.properties.source.enum` 末尾加入 `CREDENTIAL`；規則層憑證的 BLOCK 標示改用此值，個資仍為 `RULE`。
5. `/v1/chat` 與 `/v1/conversations/{conversation_id}/chat` 的 description 補：「`target.provider=ollama` 時一律本地回答，不受 `high_risk_action=BLOCK` 影響；本地不可用時 `route=BLOCK`、`reason_code=LOCAL_UNAVAILABLE`」。
6. 新端點：

```yaml
  /v1/conversations/{conversation_id}/turns/{request_id}/marks:
    patch:
      summary: 修改已完成輪次的逐則標記；只影響之後的上下文，不觸發判定或出境
      parameters:
        - { name: conversation_id, in: path, required: true, schema: { type: string, format: uuid } }
        - { name: request_id, in: path, required: true, schema: { type: string, format: uuid, pattern: "^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$" } }
      requestBody:
        required: true
        content:
          application/json:
            schema: { $ref: "#/components/schemas/TurnMarksUpdate" }
      responses:
        "200": { description: 更新後的會話, content: { application/json: { schema: { $ref: "#/components/schemas/Conversation" } } } }
        "404": { description: 會話或輪次不存在（CONVERSATION_NOT_FOUND／TURN_NOT_FOUND）, content: { application/json: { schema: { $ref: "#/components/schemas/ErrorBody" } } } }
        "409": { description: REVISION_CONFLICT、CONVERSATION_BUSY 或輪次未完成（TURN_NOT_COMPLETED）, content: { application/json: { schema: { $ref: "#/components/schemas/ErrorBody" } } } }
        "422": { description: 標記越界、顛倒或重疊 }
```

   新 schema：

```yaml
    TurnMarksUpdate:
      type: object
      additionalProperties: false
      required: [expected_revision, marks]
      properties:
        expected_revision: { type: integer, minimum: 0 }
        marks: { type: array, maxItems: 200, items: { $ref: "#/components/schemas/Mark" } }
```

   `request_id` 的 pattern 照抄既有 `ConversationChat.request_id`（`contracts/openapi.yaml:1143`）；錯誤碼 `TURN_NOT_FOUND`、`TURN_NOT_COMPLETED` 加入既有會話錯誤碼列舉（與 `contracts/openapi.yaml:1043`「- CONVERSATION_NOT_FOUND」同一列舉）。
7. 同源防線、`additionalProperties: false`、422 本體不回顯（N9、N15）照既有規則套用到新端點。

其餘欄位、原因碼、路由不變量、`/v1/rules`、金鑰端點、SQLite 結構均無差異。

## 預期回應

- `RAW` 覆寫（含金鑰與標紅字）：`{"level":"SENSITIVE","reason_code":"USER_OVERRIDE","route":"CLOUD_MASKED","spans":[{"start":6,"end":49,"type":"API_KEY"}],…}`，雲端收到的文字只有金鑰換成占位符。
- `MASK_ALL` 覆寫（模型判整則高危）：`{"level":"SENSITIVE","reason_code":"USER_OVERRIDE","route":"CLOUD_MASKED","spans":[{"start":0,"end":17,"type":"BLOCK_MASKED"}],…}`。
- 缺 `mode`：422，`{"detail":[{"loc":["body","override","mode"],"type":"missing"}]}`。
