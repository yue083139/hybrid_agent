# 立卡證據與驗證

日期：2026-10-07。範圍：需求卡與矩陣；沒有啟動儲存容器、沒有更動產品資料或凍結契約、沒有消耗評審輪次。

## 倉內現況

在本卡工作樹執行：

```text
rg -n 'N1 /v1/chat|class ChatRequest|message: Annotated|target: Target' contracts/openapi.yaml services/gateway/src/hybrid_gateway/models.py
services/gateway/src/hybrid_gateway/models.py:38:class ChatRequest(StrictModel):
services/gateway/src/hybrid_gateway/models.py:39:    message: Annotated[str, Field(min_length=1)]
services/gateway/src/hybrid_gateway/models.py:40:    target: Target
contracts/openapi.yaml:8:#   N1 /v1/chat 請求只收當則訊息 message（字串），不收對話歷史——判定只針對當則（risk-gate-mvp「多輪見 followup」），
```

既有 `chat-history-persistence` 引用保留在 web 元件規範與 web-console 提案；此次把具名 followup 落為獨立 change，沒有改既有行為斷言。`.env` 與記憶檔不需訂正，也沒有讀取憑證。

## 官方做法對標及探針缺口

知識時點為上述日期。

- [Redis persistence](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/)：有不同耐久與成本策略。本卡要求先驗證 AOF／volume／備份；正常重啟及異常停止分別驗收，不以有 container 宣稱已持久。
- [ChatGPT 會話管理](https://help.openai.com/en/articles/8809935-deleting-and-archiving-chats-in-chatgpt)：參考側欄管理模式。本卡裁剪為新增、切換、改名及刪除，跨會話自動記憶另計。

本機讀取 Docker 狀態的實際結果：

```text
docker info --format '{{.ServerVersion}}'
WARNING: Error loading config file: open C:\Users\user\.docker\config.json: Access is denied.
permission denied while trying to connect to the docker API at npipe:////./pipe/docker_engine
```

此結果只代表當次受限環境無法讀取 Docker，不代表 Docker 沒有運行。未對資料庫執行持久化探針；tasks 0.1 完成後才可定儲存選型。

## 檢查

`openspec validate --all --strict --no-interactive`：

```text
Totals: 16 passed, 0 failed (16 items)
```

`openspec status --change chat-history-persistence`：

```text
Progress: 4/4 artifacts complete
[x] proposal
[x] specs
[x] design
[x] tasks
```

儲存／安全方案、ADR、外部探針、契約批准、提案與實作評審、產品驗收及合併態 make gate 均未完成。本次只完成立卡；文件門禁結果於收尾記錄。


## 純文件門禁實錄

執行 `make gate-docs`，退出碼 0：

```text
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 16 passed, 0 failed (16 items)
gate-agents: 0 處漂移
```

文件門禁綠；雙通道評審及產品全量門禁未跑，不宣稱兩卡可開工或可合入。

## 草案評審返修

負責人於本次對話要求「開review結束後開pr合入dev」。雙通道受評版本與基線由派單原樣 `git rev-parse` 記錄；本節不將草案評審當作完整 S 定稿准入。

架構通道指出：新增多輪與持久化要求，卻在 Modified Capabilities 宣告「無」，與既有 additional-cloud-providers 的單則及不保存訊息要求互斥。本次補該能力的完整 MODIFIED delta，限定舊 `/v1/chat` 流程仍單則、不建立持久會話；另經批准的會話入口才可使用本機歷史，送出前須重新判定及遮罩。proposal、design、persistent-conversations 規格與 tasks 同步補齊，並明列尚在 change 的 web-console 分頁要求待定稿協調。

有意不改：正式 additional-cloud-providers 主規格、凍結契約、web-console 既有 change、元件規範；此批仍只有需求草案，正式變更留待批准。`.env` 與記憶檔沒有上述草案宣告的訂正需求，不讀取憑證。原純文件門禁及立卡未評審狀態是當時實錄，不覆寫為已通過產品驗收。

返修自檢 `openspec validate --all --strict --no-interactive`：

```text
Totals: 16 passed, 0 failed (16 items)
```

由原架構通道及對抗通道回驗本次 diff 後，實際結論、受評 SHA 與文件門禁實錄附 PR；回驗未返回前不宣稱閉環。
