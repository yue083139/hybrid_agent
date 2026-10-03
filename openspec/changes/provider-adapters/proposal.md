# provider-adapters — 雲端與本地模型對話轉接（v0.1）

檔位：**B**（轉接器只經 `egress.dispatch()` 呼叫、由架構測試守住）；**碰金鑰的部分（錯誤訊息、金鑰顯示，即驗收 #3 與 M-032）屬 S**，實作時拆為獨立 S 檔 PR 或整 PR 按 S 走（負責人 2026-10-03 裁，見先例正文「雲端轉接器的分檔」）｜主人：@yue083139｜狀態：**草稿——未達提案准入第 3 條，不許送審**（理由見「探針」）｜依賴：`risk-gate-mvp`（`egress.dispatch()` 與轉接器介面）、`api-key-vault`（金鑰由 `egress` 經 `vault_secret.get_secret()` 取得後傳入轉接器，轉接器不自行取金鑰；見 `risk-gate-mvp` D10）

## 首屏決策摘要（決策段兼證偽欄）

1. **各家用官方 SDK，統一成一個 `ChatProvider` 介面**（`openai`、`google-genai`、`anthropic`、Ollama HTTP）／代價：三個依賴／屬取捨：自寫 HTTP 省依賴但要自己追各家 API 變動，官方 SDK 由廠商維護。
2. **模型清單不寫死，從各家「列出模型」端點取**，使用者在設定頁選；gateway 不內建任何預設雲端模型 ID／代價：首次使用多一步選擇／屬取捨：模型 ID 更新頻繁，寫死即過時，且憑記憶寫 ID 違反准入第 4 條。
3. **MVP 不串流**，一次回整段／代價：長回答體感慢／屬取捨：串流與「回應還原占位符」（`risk-gate-mvp` D9）互動複雜（占位符可能被切在兩個片段之間），另立卡處理。
4. **轉接器只能由 `egress.dispatch()` 呼叫**，沿用 `risk-gate-mvp` 架構測試，不改出境判斷／可證偽：架構測試。

**矩陣落點**：新增 M-030（各供應商可對話）、M-031（未設金鑰時回可辨識錯誤、不出境）、M-032（供應商錯誤不洩漏金鑰）。

**merge 三問第三問**：需求證實——負責人 2026-10-03 指定支援「gpt、gemini、claude 等大型 LLMs」。

## 探針（准入第 3 條，送審前必跑）

各 SDK 的實際呼叫形狀、錯誤型別、列出模型端點的回應結構都屬倉外行為；探針需要真金鑰，**本會話無金鑰、未跑**。送審前：負責人經 `api-key-vault`（或暫以環境變數）提供三家金鑰，跑 `probes/provider_sdk_probe.py`（tasks 0.1），原樣輸出入稿後才進提案輪。SDK 版本號同樣於探針時以原樣輸出寫入，不憑記憶。

## 目標

- `ChatProvider` 介面：`list_models()`、`chat(messages, model) -> 文字`；實作 OpenAI、Gemini、Anthropic、Ollama 四種。
- `GET /v1/providers/{provider}/models`、「測試連線」（只送金鑰、不送使用者內容）。

## 邊界（本卡不做）

串流、工具呼叫／函式呼叫、多模態、計費統計、重試與備援路由（另立卡）。

## 驗收

| # | 指令 | 期望輸出 |
|---|---|---|
| 1 | `make test` | 末行 `N passed`；各轉接器以假 HTTP 回應單測，**不打真 API** |
| 2 | `make gate-provider-live`（需金鑰，不進 CI） | 四家各回一段非空回答，末行 `4/4 ok` |
| 3 | `cd services/gateway && uv run pytest -q tests/test_provider_errors.py` | 供應商回 401／429／5xx 時，錯誤訊息不含金鑰；passed |

## 實錄結果

（完成時追加）
