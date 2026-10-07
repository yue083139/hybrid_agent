# OpenAI 前端接線設計（v0.2）

## Context

負責人已批准先OpenAI與API契約，#16完整評估門檻改follow-up。現有egress是唯一解密／雲端模組入口，前端同源供應；沿用這個邊界。
知識時點2026-10-05；對標官方[Python SDK](https://developers.openai.com/api/reference/python)、[模型清單](https://developers.openai.com/api/reference/resources/models/methods/list)、[Responses](https://developers.openai.com/api/docs/guides/migrate-to-responses)。store=false僅關閉回應儲存，不宣稱所有上游資料零保留。

## Goals / Non-Goals

目標：OpenAI金鑰存入既有加密庫、讀模型、逐則問答與可辨識錯誤；先供應可操作網頁。
本階段不做其他雲端轉接器、串流、多輪歷史、分類調參、門檻改值或API金鑰明文讀回。

## Decisions

### D1 官方SDK與固定網路邊界

鎖定openai=3.24.0，使用AsyncOpenAI＋httpx2.AsyncClient；base_url固定https://api.openai.com/v1，trust_env=false、follow_redirects=false、max_retries=0。API金鑰由SecretStr傳入；SDK環境中的URL、project／organization設定不帶入。SDK日誌隔離，gateway僅記既有請求metadata。
對話先用同一金鑰讀models.list，確認target.model確實存在，才responses.create(model=target.model,input=已批准文字,store=false,stream=false,max_output_tokens=4096)，全程60秒上限；只接受completed與非空output_text，錯誤／空白／不完整回PROVIDER_ERROR。上游回答與模型ID不得回顯金鑰全文。model不經內容分類，清單驗證避免它成為任意文字出境欄位；代價是每則多一次GET，不快取憑證或清單。
證偽欄｜屬取捨：官方SDK避免自建schema，代價是依賴與有限輸出；合成transport核線路、逾時、redirect、空白／不完整／401／429／5xx與日誌零原文。探針已證SDK解析與真401，不證帳號成功回答。

### D2 兩種egress入口

/v1/chat沿原dispatch完整鏈：高危LOCAL／BLOCK；分類任一故障雲端零呼叫；敏感只送masked，回答本地還原。
新增egress.provider_metadata(provider,vault)只取已儲存金鑰並呼叫models.list，沒有message參數；API清單與連線測試共用此入口，不呼叫responses。只有egress可匯入providers與vault_secret，只有providers可匯入OpenAI SDK。metadata不做內容分類，因不攜帶使用者內容。
證偽欄｜屬取捨：分開對話與純帳號metadata，代價是架構守門新增模型清單入口；AST負例與MockTransport驗證metadata只發GET /models，不發任何使用者文字或POST /responses。

### D3 已批准的契約範圍

新增GET /v1/providers/{provider}/models：provider為openai，200={provider:openai,models:[{id:符合既有model ID約束}]}。
新增POST /v1/providers/{provider}/test：provider為openai，無requestBody；200={provider:openai,connected:true}。驗證已儲存金鑰能取得模型清單，不保證特定模型權限或對話配額。
兩者沿用既有來源守門；409／503／502只回code、未知provider為422。連線測試若帶非空body，以不回顯輸入的422拒絕，避免暗收明文金鑰或message。回應封additionalProperties，API Cache-Control:no-store。/v1/chat、金鑰端點與原錯誤enum不改。
證偽欄｜可證偽：契約schema測試與真HTTP同源實錄；金鑰未設零對外、未知provider與惡意Origin拒絕。負責人最新「API契約審批通過」適用上述草稿功能收斂。

### D4 前端接線與互動

保留本地對話；使用者切到OpenAI後讀取模型清單，先選模型才送出，模型ID不寫死。未設金鑰提示去設定頁；儲存仍立即清空輸入、只顯示末四碼。設定頁OpenAI增加連線測試；其餘金鑰庫功能保留並註明對話轉接待補。
模型清單失敗可重新載入；切換供應商或離開頁面後，舊清單回應不可覆寫新狀態。busy期間選擇與送出禁用，重新整理清空對話與選型；只送當則內容。錯誤、模型ID、回答用React文字呈現。
證偽欄｜屬取捨：使用者多一步選型以避免寫死雲端預設；清單不提供能力標籤，選到不支援文字模型可固定錯誤重選。前端負例核過期回應、錯誤重試、XSS文字、只送當則及金鑰不存瀏覽器。

### D5 誠實報門禁與真人驗收

make gate-pr、build與本機HTTP整合必須實跑；provider-live需要使用者在網頁提供真金鑰，再核真模型清單與非空回答，未跑保持明示。#16與M-053／M-055完整評估仍紅，依2026-10-05負責人裁不阻塞本階段接線，故障高危／零出境規則保持。
證偽欄｜屬取捨：先交付操作流程，保留已知分類殘留風險由@yue083139的#16追；PR首屏明示owner裁、完整評估紅、真雲端驗收未跑，不能以mock回應冒稱產品全驗收通過。

## Risks / Trade-offs

分類漏判與遮罩誤擋 → #16附真棧紅色實錄；上游模型不相容 → 固定錯誤與重新選型；真金鑰未提供 → 先完成接線與離線驗收，真回答不認綠；SDK日誌 → 隔離命名空間並驗收不得含金鑰與原文。

## Migration Plan

整合既有卡與探針 → 四件套提案雙通道 → 先紅驗收 → 契約／SDK／egress／前端 → PR門禁＋真HTTP → 實作雙通道 → 供應網頁填真金鑰；各卡PR保留自己的依賴及真實狀態。

## Open Questions

無；真金鑰由使用者在本機網頁輸入，不經聊天或入庫，帳號模型權限不預先假設。
