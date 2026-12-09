# 會話最小可用編號 v1.0

檔位：B。選擇以現存完整名稱找最小正整數；代價是掃描最多 128 筆；刪除空缺測試可證偽。
選擇加密快照 CAS 保護建立；代價是競態最多重算 8 次；並行與改名測試可證偽。
選擇不改 UUID 或既有標題；代價是舊名稱保持；重建 store 測試可證偽。
矩陣落點：eval/acceptance/matrix.yaml 新增 M-083。

## Why

使用者已證實刪除「新對話 11」後新建仍成為 12，要求回到最小可用數字。既有 create 呼叫 Redis INCR，序號不因刪除釋放。

## What Changes

- 新建時從 1 起尋找未被現存會話完整名稱占用的「新對話 N」。
- 刪除或改名釋放名稱；自訂名稱完全等於候選名稱則仍占用；不重新命名既有會話。
- 以現存密文快照 CAS 防止並行建立或改名使用過期名稱集合；失敗重算最多 8 次，耗盡回既有 REVISION_CONFLICT。
- 舊 Redis ordinal 鍵保留但不再讀寫；不更改 API、加密格式、出境流程與憑證。

## Capabilities

### New Capabilities

無。

### Modified Capabilities

- persistent-conversations：新增預設會話名稱最小可用數字要求。

## Impact

history.py、history_redis.py、合成 backend、會話/API/Redis 測試；無新增依賴。此為已證實 bug 修正，產品現在需要；成本最多 128 筆既有解密與一個 CAS，原流程已解密全部會話。

## 事實輸出

基線 git rev-parse origin/dev：

~~~text
af7c251e258d8ebf3b6b426fc88ebd4671bd1d35
~~~

git grep -n ordinal -- :/（相關產品輸出）：

~~~text
services/gateway/src/hybrid_gateway/history.py:136:        ordinal = await self.backend.ordinal()
services/gateway/src/hybrid_gateway/history.py:139:            title=f"新對話 {ordinal}",
services/gateway/src/hybrid_gateway/history_redis.py:82:    async def ordinal(self):
services/gateway/src/hybrid_gateway/history_redis.py:86:                value = await connection.incr("history:v1:ordinal")
services/gateway/tests/history_helpers.py:20:    async def ordinal(self):
~~~
