# 本地回答取消時長限制 v1.0

## Context
既有三層期限見 proposal 原樣診斷；沿用 envelope、CAS 與同連線 WAITAOF。

## Goals / Non-Goals
移除本地生成的時間上限，保留風險判定與雲端期限、故障零出境及未知結果不得重播。

## Decisions

### D1 本地生成取消 read timeout
_call 增加僅供 answer 傳入的 read_timeout=None；預設 30 不變。聊天 POST 的 connect/write/pool 仍 30，status/show 仍用 client 原本 30。無回應時可持續等待，連線失敗與取消仍失敗。
證偽欄：可證偽；probes/local_answer_deadline_probe.py → probes/results/local-answer-deadline.txt：
~~~text
{'connect': 30, 'read': None, 'write': 30, 'pool': 30}
reschedule(None): None expired: False
~~~

### D2 僅本地生成取消會話總期限
保留 asyncio.timeout(240)；prepare_context 完成且 started 寫入已耐久確認後，target=ollama 或 HIGH_RISK 降級且 route 非 BLOCK 時才 reschedule(None)。雲端與 BLOCK 保留原期限。
證偽欄：屬取捨，理由是先完整判定才決定本地／雲端，避免初始化無期限。使用縮短的假 deadline 證明本地可超過，雲端仍逾時，判定故障仍零出境。

### D3 CAS 心跳延長既有 lease
新增 renew：load、核 token/started/未過期，reservation.lease=self.clock()+300，encode 後 CAS 寫回且等待 WAITAOF；不改 conversation revision、updated_at 或 turns。run_with_lease 在生成開始前先 renew，之後每 60 秒 renew。生成與續期任一完成時使用 FIRST_COMPLETED，續期錯誤優先拋出並取消生成，finally 取消並 await 兩個子任務。結束後原 complete 保存結果。
證偽欄：屬取捨，理由是保留重啟結果未知語意而不改格式；代價是密文週期寫入。虛擬 clock 跨 300 秒、CAS／耐久錯誤、取消／刪除／重啟負例守住。

### D4 續期失敗固定拒絕
本地 dispatch 的 HistoryError 先嘗試 store.fail 記錄；fail 的 HistoryError 不覆蓋原錯誤。取消交由既有 started lease 過期顯示 unknown，不以同 request_id 再生成；不修改雲端 dispatch、分類 prompt/model、遮罩、金鑰或契約。
證偽欄：屬取捨，理由是單次推論結果未知不可自動重播；生成 coroutine 必須在續期故障或父任務取消時被取消並收尾。

對標知識時點：2026-10-12。採 [HTTPX granular timeout](https://www.python-httpx.org/advanced/timeouts/) 與 [Python 3.12 Timeout.reschedule](https://docs.python.org/3.12/library/asyncio-task.html)；只移除回應讀取與生成總期限，保留連線等期限。依賴探針已先實跑。

## Risks / Trade-offs
可長期占用模型與 reservation；使用者刪除後下一次續期停止，服務中斷後仍依 300 秒 lease 變 unknown。不新增 UI 取消功能。

## Migration Plan
無資料遷移；上線更新程式與重啟。回滾還原本卡程式，既有 envelope 仍可讀。
