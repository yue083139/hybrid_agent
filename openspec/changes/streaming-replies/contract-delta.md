# 串流回覆契約差異草案（v0.2）

狀態：負責人 2026-12-13 原話「串流回覆＋停止生成：契約提案寫好後不用再等我批，直接進入實作。repo 其他規定照舊，包括只有我能推送。」涵蓋本卡定稿版契約差異；定稿（提案輪評審收斂）後才改 `contracts/openapi.yaml`，抬頭補一行本卡批准註記（含原話）。依據：design D1、D2、D6。

**基準**：`contracts/openapi.yaml` 0.10.0（`079c30f`）。

## 精確差異

1. `info.version` 0.10.0 → 0.11.0。理由：新增兩條路徑、`ChatResponse` 選填欄位、兩處錯誤碼列舉各加一值；既有路徑與必填欄位不變。抬頭加一行：`# streaming-replies：新增 /v1/chat/stream、/v1/conversations/{conversation_id}/chat/stream（text/event-stream）、StreamDelta schema、ChatResponse 選填 stopped 與其不變量、ErrorBody 與 ConversationTurn.error_code 加 LOCAL_UNAVAILABLE（v0.11.0），負責人 2026-12-13 原話「串流回覆＋停止生成：契約提案寫好後不用再等我批，直接進入實作。repo 其他規定照舊，包括只有我能推送。」`
2. `components.schemas.ChatResponse.properties` 加入

```yaml
        stopped:
          const: true
          description: 使用者中斷串流而停止；answer 為已顯示的部分（可為空字串）。未停止時不帶此鍵
```

   `allOf` 加入兩條不變量：

```yaml
        # streaming-replies：停止只發生在已有模型回答的路由
        - if: { required: [stopped] }
          then: { properties: { route: { enum: [CLOUD, CLOUD_MASKED, LOCAL] }, answer: { type: string }, sources: { maxItems: 0 } } }
```

3. 新增 `components.schemas.StreamDelta`：

```yaml
    StreamDelta:
      type: object
      additionalProperties: false
      required: [text]
      properties:
        text: { type: string, minLength: 1, description: 已在本機還原的回答片段 }
```

4. 新增路徑 `/v1/chat/stream`：

```yaml
  /v1/chat/stream:
    post:
      summary: 同 /v1/chat，回答以 Server-Sent Events 逐段送出
      description: >-
        判定、覆寫、遮罩與出境前置檢查（供應商停用、金鑰、金鑰庫）在回應 200 之前完成，之前的錯誤以與 /v1/chat 相同的狀態碼與 ErrorBody 回應。
        200 之後只有三種事件：delta（StreamDelta）、done（ChatResponse）、error（ErrorBody）；
        恰好一個終止事件（done 或 error），done 的 answer 等於全部 delta.text 依序串接；
        route=BLOCK 時只有 done。用戶端中斷連線即停止生成。
      requestBody: （同 /v1/chat）
      responses:
        '200':
          description: text/event-stream
          headers: { Cache-Control: { schema: { type: string, const: no-store } } }
          content:
            text/event-stream:
              schema: { type: string }
        （其餘狀態碼照抄 /v1/chat 的 403／409／422／503，皆 application/json；無 502——上游錯誤在 200 之後以 error 事件 PROVIDER_ERROR 送）
```

5. 新增路徑 `/v1/conversations/{conversation_id}/chat/stream`：參數、請求本體與 200 之前的錯誤回應同 `/v1/conversations/{conversation_id}/chat`；200 同上，`done` 的 `data` 為 `ConversationChatResponse`；description 另寫「同 request_id 已完成時只送一個 done；中斷連線時該輪以 completed、result.stopped=true 保存已送出的部分」。

6. `ErrorBody.code` 與 `ConversationTurn.error_code` 兩處列舉各加 `LOCAL_UNAVAILABLE`（design D4「本地中途失敗」：本地模型已送出部分回答後失敗）；只會出現在串流 `error` 事件與其會話輪次，JSON 端點不會回此碼。

## 不改

- `/v1/chat`、`/v1/conversations/{conversation_id}/chat` 兩條路徑的定義一字不改。它們共用的 `ChatResponse` 多了選填 `stopped`，但這兩條路徑的回應永不帶此鍵（未停止即省略，design D6 的 `exclude_if` 機制、探針 P4），所以回應本體與 0.10.0 相同。
- `ConversationTurn.status` 列舉不改（不加 stopped，design D6）。
- 其餘錯誤碼不改：`error` 事件沿用既有代碼，只新增第 6 項一個。

## 驗證

`ops/tests/test_contract_schema.py`：版本斷言改 `>=` 0.11.0（照 `:576` 註解慣例）；新路徑存在且 200 的 content 只有 `text/event-stream`；`StreamDelta` 存在；`ChatResponse` 正例（帶 `stopped` 的 CLOUD／LOCAL、空字串 answer）通過、負例（`stopped`＋`BLOCK`、`stopped`＋`answer: null`、`stopped`＋非空 `sources`、`stopped: false`）被拒；變異實錄：刪掉新不變量 ⇒ 負例轉紅；`ErrorBody`、`ConversationTurn.error_code` 皆含 `LOCAL_UNAVAILABLE`。
