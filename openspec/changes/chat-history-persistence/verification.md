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

## 2026-10-10 v0.1：實作前儲存探針

歷史記錄保留；本次 Docker 已可用。只使用合成資料與獨立容器／volume，沒有讀取產品金鑰或資料。正式契約與產品入口尚未修改。

### store

原樣輸出（probes/results/2026-10-10-conversation-store.json）：

```json
{
  "synthetic_only": true,
  "published_ports": [],
  "engines": [
    {
      "engine": "redis",
      "version": "7.4.11",
      "image": "redis@sha256:858f009f9709ce576febc734aa78b8f6d624b82571f9ddb6bda4377c833b3499",
      "checks": {
        "same_connection_fsync_ack": true,
        "normal_restart": true,
        "sigkill_recovery": true,
        "container_recreation": true,
        "capacity_rejected": true,
        "no_eviction": true,
        "no_plaintext_on_disk": true,
        "backup_restore": true,
        "disk_full_not_acknowledged": true
      },
      "used_memory_bytes": 1037024,
      "container_memory": "6.863MiB / 15.44GiB",
      "disk_bytes": 360,
      "elapsed_ms": 8104
    },
    {
      "engine": "sqlite",
      "version": "3.46.1",
      "image": "python@sha256:63828510c8b5ccce3bf0d6fabd6f3d17d4effa1ffe690f80a67c8e2d394e03ee",
      "checks": {
        "normal_restart": true,
        "sigkill_recovery": true,
        "container_recreation": true,
        "backup_restore": true,
        "capacity_rejected": true,
        "no_eviction": true,
        "no_plaintext_on_disk": true
      },
      "disk_bytes": 16384,
      "container_memory": "8.309MiB / 15.44GiB",
      "elapsed_ms": 6377
    }
  ],
  "passed": true,
  "wrong_key_rejected": true,
  "cleanup": "passed"
}
```

### crypto

原樣輸出（probes/results/2026-10-10-conversation-crypto.json）：

```json
{
  "synthetic_only": true,
  "checks": {
    "roundtrip": true,
    "plaintext_absent": true,
    "other_domain_rejected": true,
    "wrong_key_rejected": true,
    "tamper_rejected": true,
    "id_swap_rejected": true
  },
  "passed": true
}
```

### redis-client

原樣輸出（probes/results/2026-10-10-conversation-redis-client.json）：

```json
{
  "synthetic_only": true,
  "redis_py": "6.4.0",
  "passed": true,
  "checks": {
    "same_connection_waitaof": true,
    "cas_conflict_rejected": true,
    "delete_not_resurrected": true,
    "retries": 0
  },
  "loopback_only": true,
  "cleanup": "passed"
}
```

重現：使用 Python 3.12、cryptography 及 redis-py==6.4.0，執行 probes/conversation_store_probe.py、conversation_crypto_probe.py、conversation_redis_client_probe.py。客戶端探針僅使用臨時迴環埠；其他探針無發布埠。清理限本次已驗名稱及 label 的資源。

知識時點 2026-10-10：[Redis 持久化](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/)、[WAITAOF](https://redis.io/docs/latest/commands/waitaof/)、[SQLite WAL](https://sqlite.org/wal.html)、[備份 API](https://sqlite.org/backup.html)、[redis-py asyncio](https://redis.readthedocs.io/en/v6.4.0/examples/asyncio_examples.html)、[重試設定](https://redis.readthedocs.io/en/v6.4.0/retry.html)。選已實測 SDK，不宣稱最新。

永久負例 ops/tests/test_conversation_store_probe.py：檢查失敗與清理失敗退出 1，不符名稱／label 不得刪除。M073–M076 尚未完成產品覆蓋，本節只是子驗收；前卡 gate-eval 放行不自動沿用。

本次文件門禁及負例原樣輸出：

```text
4 passed in 1.14s
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 13 passed, 0 failed (13 items)
gate-agents: 0 處漂移
```

## v0.2：提案藥方與原通道回驗

自證反例原樣輸出：

```text
single=SENSITIVE aggregate=SAFE
single_spans=1 aggregate_spans=0
aggregate_raw_id=True
```

訂正：逐則與整體取最高風險，投影合併全部片段再遮罩，不直接信任整體結果；補 cloud-providers MODIFIED delta。位移原型原樣輸出如下，尚未接產品 egress。

```json
{
  "synthetic_only": true,
  "prototype_only": true,
  "checks": {
    "projected_ids_masked": true,
    "risk_not_downgraded": true,
    "literal_placeholder_preserved": true,
    "json_framing_preserved": true,
    "decoded_restoration": true,
    "original_roundtrip": true
  },
  "passed": true
}
```

永久負例含「讓 mask 原樣回傳」的變異，探針會退出 1、passed=false。

```text
All checks passed!
6 passed in 0.64s
```

精確契約草案自證（合法 Target 與短訊息先驗成功，長訊息再驗拒絕）：

```text
schema patch: 10 schemas valid
draft acceptance: required update, sealed fields, long message rejected
paths added: 3
```

歷史 v0.1 派單及回報刻意保留原文；後續回驗只掃藥方落點，不另開整卡輪。

### v0.2 提案閉環

原紅隊回驗 proposal-recheck-red.review-red.md：CLEARED。原架構回驗 proposal-recheck-arch.review-arch.md：CLEARED。只認提案／原型，不代替產品評審。

ops 全量首次選到 Windows WSL bash，pre-push 的 Windows 路徑不相容，7 failed、91 passed；改以 Git Bash 優先的 PATH 重跑原樣輸出：

```text
98 passed in 7.33s
```

當前都綠否：提案雙通道綠、儲存／加密／投影探針綠、永久負例與文件門禁綠；負責人契約批准未到，產品測試、真棧、實作雙通道及合併態 make gate 未跑。契約與 ADR v0.2 批准後續做剩餘 10 個任務；正式契約、主規格及產品碼仍未改。

隔離評審收尾：git worktree 已移除四個評審副本；Temp 中各副本的 .tmp/pytest-of-user 因 ACL 拒絕存取仍有殘留，Remove-Item 未完成，不能採信其最後印出的清理完成訊息。沒有清除權限或擴大刪除範圍；殘留為本次合成測試暫存，不影響已保存回報。

## 2026-10-10 負責人批准與驗收先行

負責人原文：「批准 v0.2 契約草案」。此為前一則具體批准請求的回覆，按同版契約與其引用 ADR 設計實作，不新增另一次批准流程。

後端首次紅測試：pytest test_conversations.py test_conversation_egress.py → 2 errors during collection，ModuleNotFoundError: hybrid_gateway.history_errors；產品尚未實作，先保存驗收落點。

介面先行紅測試：vitest Conversations.test.tsx --pool=threads --maxWorkers=1 → Failed to resolve import ./Conversations；新增介面前保存此輸出。預設 fork worker 首次逾時未實跑，改單 threads worker 後才採信紅測試。

## 2026-10-10 實作驗證

負責人桌面／窄版實測回覆原文：「桌面與窄版操作正常」。環境僅用合成資料及假模型，未呼叫真雲端。

全量 make gate 原樣摘要：

```text
484 passed in 36.89s
98 passed in 7.56s
60 passed (7 files)
gate-zh-hant: 0
gate-secrets: 0 findings
Totals: 15 passed, 0 failed (15 items)
gate-agents: 0
預熱 1: NOT_READY
預熱 2: NOT_READY
預熱 3: NOT_READY
gate-eval: FAIL
```

隔離 origin/dev 3eaa062 基線，以 PYTHONPATH 指向基線 gateway 原碼再跑 ops/gate_eval.py，同樣三次 NOT_READY；輸出見 probes/results/2026-10-10-baseline-eval.summary.json。失敗為 incomplete_or_invalid_results、warmup_not_ready，未改分類模型或延伸上一卡豁免；本卡仍不都綠，不合入。

產品探針原樣輸出見 probes/results/2026-10-10-conversation-product.json：idempotent_no_regeneration、gateway_recreation、assistant_history_remasked、started_unacknowledged_zero_cloud、unknown_not_replayed、normal_restart、sigkill、container_recreation、production_cold_backup、production_backup_restore 全 true。分類 26 次、API 合成情境 338 ms、容器 6.82 MiB；此數字不代表真 Ollama 延遲或雲端計費。

最終來源防護優先順序改動的定點 API 驗證：12 passed in 8.76s。實作雙通道評審待回報。

最終產品探針重跑：passed=true、cleanup=passed；classification_calls=26、api_scenario_ms=328、container_memory=7.016MiB / 15.44GiB，全部十項檢查通過。
Ollama 唯讀診斷原樣：GET /api/tags → 200，模型列表 []。本機缺少 gate-eval 所需 qwen3:4b，未自動下載或改分類模型。

## 實作評審與修復

紅隊實作 CLEARED；架構 NOT CLEARED(0B/2M/0m)。問題：錯金鑰仍可新增混入密文、完成未確認卻直接回放成功。主會話獨立複核，新增永久負例的原樣摘要：3 failed, 14 deselected in 0.49s。
修復：新增先驗全部既存 envelope；完成回放同密文 CAS＋耐久確認且 revision 不變，失敗不生成。Store 與 API 初次回歸：29 passed in 8.67s；再補兩項 API 入口負例。
兩評審的 git worktree 清理再次因 Temp ACL 殘留報 Directory not empty，未當作清理成功。紅隊因隔離 Docker 權限拒絕未實跑真棧，主會話的合成專用 Docker 探針已實跑，不以單元測試冒充。

## 最終閉環狀態

紅隊 implementation-dispatch-red.review-red.md：CLEARED。架構原開方 implementation-recheck-arch.review-arch.md：CLEARED，31 passed in 9.45s；回報僅將一處簡體字正規化為繁體，結論與證據未改。

修復後 make gate 原樣摘要：

```text
489 passed in 39.04s
98 passed in 5.85s
Test Files 7 passed (7)
Tests 60 passed (60)
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 15 passed, 0 failed (15 items)
gate-agents: 0 處漂移
預熱 1: NOT_READY
預熱 2: NOT_READY
預熱 3: NOT_READY
gate-eval: FAIL
```

修復後產品專用探針：十項 checks=true、passed=true、cleanup=passed，分類 26 次、合成情境 326 ms、Redis 記憶體 6.07 MiB。分類／雲端仍是合成替身，不認真模型延遲或計費。原樣 JSON 已入庫。

評審：提案雙通道綠；實作雙通道及原開方回驗綠。驗證：gate-pr 綠；專用真 Redis 探針綠；負責人桌面及窄版實測綠；gate-eval 紅（dev 基線同病，本機模型列表空）。負責人實作終審未完成，尚未推送或合入；M-073～M-076 不先改 covered，task 3.2 保留未完成。
不都綠，紅在 gate-eval、歸因本機 Ollama 缺少 qwen3:4b

負責人實測用的合成預覽程序已結束，專用 container／volume 依 prefix 與 label 核對後清理；preview_cleanup=passed。未修改的隔離 dev 基線工作樹已移除。
