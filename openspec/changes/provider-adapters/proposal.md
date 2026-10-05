# OpenAI 前端接線提案（v0.2）

檔位：S；主人：@yue083139；狀態：負責人已裁方向與API契約，提案待雙通道。
負責人2026-10-05原話：「16門檻記為follow-up，優先接線前端，API契約審批通過，雲端先實作OPENAI」。

## 首屏決策摘要

- 先完成OpenAI與既有Ollama對話、金鑰庫、前端；其他供應商交具名follow-up，代價是暫時只有一家雲端可用。
- 使用官方SDK的Responses API，固定OpenAI網址、store=false、不串流、不重試；代價是上游錯誤直接回固定錯誤。
- 對話只經egress.dispatch；模型清單及連線測試只經egress的metadata入口，代價是兩種入口須架構驗收。
- 動態模型清單、不寫死雲端模型ID；清單不保證每個模型支援文字對話，代價是選用不相容模型時須顯示固定錯誤。
- #16門檻依負責人裁為follow-up，保留紅色實錄；故障高危、遮罩與零出境規則保持，以永久負例驗收。

矩陣落點：M-030～M-034；M-053／M-055保持真實部分完成與#16 follow-up。

## Why

目前前端只能選Ollama，金鑰庫在另一工作樹，雲端轉接器仍是stub。負責人要先完成「開網頁→填金鑰→選模型→看回答」，需求已證實。

## What Changes

- 整合既有前端、加密金鑰庫、分類鏈；前端增加OpenAI選擇、讀取模型清單、固定錯誤與連線測試。
- **BREAKING**：增加GET /v1/providers/{provider}/models與POST /v1/providers/{provider}/test；本階段provider只接受openai。模型清單回provider／models[{id}]，連線測試回provider／connected；不收明文金鑰或使用者內容。
- metadata沿用409 KEY_NOT_CONFIGURED、503 VAULT_UNAVAILABLE、502 PROVIDER_ERROR、403來源拒絕及422安全驗證本體。
- /v1/chat原契約保持；只送當則message、指定model；所有雲端錯誤不轉傳上游本體。

## Capabilities

### New Capabilities

- `cloud-providers`：第一階段OpenAI文字對話、模型清單與連線測試；其他兩家由follow-up補齊。

### Modified Capabilities

無；未歸檔前端與風險卡作既有依賴。

## Impact

contracts、gateway providers／egress／app／型別、前端、官方SDK依賴與永久驗收。不改資料庫migration、分類提示或原本風險合併口徑。真金鑰與回答未測，不以合成回應假稱真回答。

## 探針與實錄

先跑probes/openai_sdk_probe.py，退出0，實錄2026-10-05-openai-sdk-probe.json：openai=3.24.0、httpx2=2.13.1；models_parsed=1、output_text_parsed=true、success_source=synthetic_transport。
線路原樣：GET /v1/models；POST /v1/responses，body_keys=[input,max_output_tokens,model,store,stream]。真連線只用全零假金鑰：401 AuthenticationError。真模型清單與回答未跑，帳號權限、用量與真回答保持待驗收。

## follow-up

主人均@yue083139：#16完整安全門檻與規則誤擋；Gemini／Anthropic轉接器及其真棧；多輪歷史、串流、模型能力過濾。首階段門禁只報實跑結果，不把#16紅色改成綠色。
