# 雲端連網搜尋契約差異草案（v0.2）

狀態：待負責人原話批准；批准前不改 contracts/、gateway 對外型別與前端 parser。

## 精確差異

1. `contracts/openapi.yaml` 的 info.version 從 0.3.0 升為 0.4.0；抬頭補一行本卡批准註記（收到裁定後才寫）。
2. `components.schemas` 新增：

```yaml
    Source:
      type: object
      additionalProperties: false
      required: [url, title]
      properties:
        url: { type: string, maxLength: 2048, pattern: '^https://[^\s/?#:@]+(:[0-9]+)?([/?#][^\s]*)?$' }
        title: { type: string, minLength: 1, maxLength: 300 }
```

3. `ChatResponse.required` 加入 `sources`；`properties` 加入 `sources: { type: array, maxItems: 20, items: { $ref: "#/components/schemas/Source" }, description: 雲端搜尋引用來源；非雲端路由為空陣列，不做占位符還原 }`。
4. `ChatResponse.allOf` 新增不變量：`if route ∈ {LOCAL, BLOCK} then sources maxItems: 0`。
5. `/v1/chat` 200 的 description 補「雲端路由可能附 sources」。

其餘欄位、錯誤碼、路由不變量、`additionalProperties: false`、/v1/providers/*、金鑰端點、migration 均無差異。

## 預期回應

SAFE 雲端：`{"answer":"…","level":"SAFE","categories":["NONE"],"spans":[],"reason_code":"CLEAN","route":"CLOUD","requested_provider":"anthropic","sources":[{"url":"https://example.com/synthetic","title":"合成來源"}]}`。
本地或拒絕：`"sources":[]`。

## 原樣對碼

`grep -n "ChatResponse:" -A4 contracts/openapi.yaml`：

```text
323:    ChatResponse:
324-      type: object
325-      additionalProperties: false
326-      required: [answer, level, categories, spans, reason_code, route, requested_provider]
327-      allOf:
```

批准範圍：上列五項差異與相應接線實作；批准不代表真帳號驗收或合併終審通過。
