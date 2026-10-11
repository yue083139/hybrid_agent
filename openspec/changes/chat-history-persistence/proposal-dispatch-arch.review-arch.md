一句話結論：發現一個阻斷、一個重要問題；最重者會讓逐則已辨識的敏感資料在組裝上下文後漏遮罩出境。

發現 1｜阻斷
  哪兒：openspec/changes/chat-history-persistence/design.md:46–47
  什麼錯：方案只保留逐則的高危判定，敏感判定及片段則被完整 JSON 的重新判定取代；JSON 跳脫可能使原本命中的規則失效。
  會怎樣：使用者送出統編標籤、七個換行及統編時，逐則會辨識並遮罩；組裝後若模型判安全，統編便以未遮罩內容送往雲端。
  怎麼修：保留所有逐則風險的最高等級，將逐則片段正確映射至序列化上下文並建立全域遮罩；無法確認完整覆蓋時拒絕出境。
  證據：指定 Python 執行下列合成反例，無網路呼叫 → `SENSITIVE SAFE {} True`，依序表示逐則敏感、完整上下文安全、映射為空、未遮罩統編仍存在。
```python
import sys, json, asyncio
from types import SimpleNamespace
sys.path.insert(0, 'services/gateway/src')
from hybrid_gateway.risk import classify
c = SimpleNamespace(structured=lambda m, s: asyncio.sleep(
    0, result=json.dumps({'injection': False, 'evidence': ''}
    if 'injection' in s['properties']
    else {'level': 'SAFE', 'categories': [], 'reason': ''})))
t = '統編' + chr(10)*7 + '00000000'
j = json.dumps([{'role': 'user', 'content': t}], ensure_ascii=False)
a = asyncio.run(classify(t, c, 'BLOCK'))
b = asyncio.run(classify(j, c, 'BLOCK'))
print(a.result.level, b.result.level, b.mapping, '00000000' in b.masked)
```

發現 2｜重要
  哪兒：openspec/changes/chat-history-persistence/proposal.md:35–38；openspec/specs/cloud-providers/spec.md:11
  什麼錯：本卡只增補 Gemini／Anthropic 的歷史入口例外，OpenAI 主規格仍明文要求只有當則內容出境、不帶歷史。
  會怎樣：使用者選 OpenAI 續聊時，實作者依本稿送歷史便違背主規格；依主規格實作則無法提供本卡承諾的歷史上下文。
  怎麼修：補上 OpenAI 能力的修改規格，明定單則限制適用舊入口，新會話入口適用本卡安全上下文要求。
  證據：`git grep -n '只有當則\|不帶歷史' -- :/openspec/specs/cloud-providers/spec.md` → 主規格明文禁止歷史；`git diff --name-only 3eaa06231c228782396b010ac355fc415c3d591e HEAD` → 無該能力的修改規格。

外包檢查：派單斷言都有稿內落點，沒有以問句代替決策；但「已自對碼」只是重述結論與理由，沒有獨立驗證輸出，此點列後續補強，不另計阻塞。

驗證：探針負例與架構測試共十四項通過；儲存容器探針僅核閱腳本與既存原樣輸出，本輪未重跑。工作樹未修改。

我查閱的檔案：本卡 proposal、design、tasks、三份 delta specs、contract-delta.md／yaml、verification.md；正式契約；風險、出境、雲端供應商、金鑰庫與搜尋主規格；三份 ADR；既有 risk、rules、egress、models 與分類解析實作；三支會話探針及結果；探針負例、架構與契約測試、Makefile；「單則」「分頁」引用全集。

NOT CLEARED(1B/1M/0m)