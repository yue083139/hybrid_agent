# 本地回答取消時長限制 v1.0

檔位：S；本卡會調整共用會話生成入口的期限，按較高檔評審。
選擇僅本地生成取消讀取與總期限；代價為可長時間占用模型；本地超時與雲端期限測試可證偽。
選擇每 60 秒續期 300 秒 CAS 保留；代價為週期性密文寫入；跨 300 秒與故障負例可證偽。
選擇分類、metadata、雲端期限保持；代價為判定仍可能拒絕；故障零出境測試可證偽。
矩陣落點：eval/acceptance/matrix.yaml 新增 M-084、M-085。

## Why

使用者原話：「本地回答先拿掉時長限制」。合成長回答經 gateway 約 32 秒得到 SAFE／BLOCK／LOCAL_UNAVAILABLE，直接本機 Ollama 約 65 秒成功；短回答約 4.8 秒成功。需求已證實。

## What Changes

- 本地 answer 的聊天回應 read timeout 設為 None；連線、送出與 pool 仍 30 秒，metadata 仍原設定。
- 會話在風險判定完成且確定走本地生成後，取消原 240 秒總期限；純本地與高危本地降級皆適用。明確 BLOCK 不取消期限。
- 生成期間每 60 秒以 CAS 續期現有 300 秒 started reservation；不改 revision、標題或訊息，成功耐久確認才繼續。
- 續期失敗、刪除或取消時停止本次生成，保留既有失敗／結果不確定語意；重啟後無續期仍過期為 unknown，不自動再生成。
- 分類 30 秒、上下文重判 120 秒、雲端期限、雲端停用與本地模型驗證保持；無契約與資料格式變更。

## Capabilities

### New Capabilities
無。

### Modified Capabilities
- persistent-conversations：本地回答無生成時長限制，存續期間保留不失效，中斷仍不得重播。

## Impact
ollama_client.py、history.py、api/conversations.py 及永久測試；無新增依賴。每分鐘增加一次既有 envelope 密文 CAS 與 WAITAOF，傳輸量隨單會話大小增加。

## 原樣證據
基線 git rev-parse HEAD：
~~~text
804c7a9b5e7d757f65e0e57b09b2a6bcf4544e42
~~~
合成診斷原樣摘要：
~~~text
gateway elapsed_ms: 32033; level: SAFE; reason_code: LOCAL_UNAVAILABLE; route: BLOCK
Ollama elapsed_ms: 65443; done: true; answer_characters: 7507
~~~
依賴探針原樣輸出見 probes/results/local-answer-deadline.txt。
