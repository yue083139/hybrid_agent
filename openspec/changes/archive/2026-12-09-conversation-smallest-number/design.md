# 會話最小可用編號 v1.0

## Context

動機與基線輸出見 proposal；現有 create 已解密全部會話，再呼叫 Redis INCR。

## Goals / Non-Goals

讓名稱補空缺，且保留 UUID、加密與錯誤契約。範圍限預設名稱建立。

## Decisions

### D1 以完整名稱集合尋找最小正整數

從 1 遞增到候選「新對話 N」不在已解密名稱集合；不解析任意尾碼，因此「新對話 01」或「新對話1」不占用「新對話 1」。刪除與改名自然釋放，完全相符的自訂名稱仍占用。
證偽欄：屬取捨，理由是名稱避重、無須改儲存格式；驗收覆蓋中間空缺、刪光、重建 store、手動改名與完全相符名稱。

### D2 在既有 create CAS 加入加密快照比較

create 收集 key→密文，write 增加僅建立時使用的 snapshot 參數；Lua 檢查現存 key 數量與每個快照值一致後，才建立新密文。改名、刪除及另一建立都令過期快照失效；最多重算 8 次後回 REVISION_CONFLICT。只讀故障、損毀及耐久確認錯誤直接拒絕，不自動重試不確定寫入。快照只含已有密文，不另存標題明文。
證偽欄：屬取捨，理由是沿用既有 Redis CAS，不引入新鎖、明文索引或 migration；代價是其他訊息更新也可能造成重算，受 8 次上限限制。

對標（2026-10-11）：[Redis 官方 Lua 原子執行](https://redis.io/docs/latest/develop/programmability/eval-intro/)，沿用單機既有 EVAL 與同連線 WAITAOF。提案期只讀 EVAL 探針原樣輸出（未寫產品資料）：

~~~text
python -c 'import redis; r=redis.Redis(host="127.0.0.1",port=16379,socket_timeout=2); print(r.eval("return {1, #KEYS, #ARGV}", 0))'
[1, 0, 0]
~~~

### D3 停用舊累加器

移除 backend.ordinal 與測試 sequence；舊 history:v1:ordinal 鍵有意不刪、不讀、不寫，避免碰既有資料。部署只更新程式；回滾恢復原累加語意。
證偽欄：屬取捨，理由是不需要 migration；既有資料與名稱保持。

## Risks / Trade-offs

快照最多 128 筆密文，額外傳輸可能較大；CAS 衝突用有界重算，持續競爭明示衝突。手動改名可自行製造重名，本卡只保證建立時候選名稱未被占用。

實作期真棧快照負例與 WAITAOF 輸出另見 probes/results/conversation-number-redis.txt。

## 驗收

新增 services/gateway/tests/test_conversation_numbering.py 與 Redis 真棧合成快照測試；先跑原碼得到失敗，再實作，最後 make gate-pr。
