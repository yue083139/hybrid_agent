# Gemini／Claude 雲端接線提案（v0.1）

檔位：S；主人：@yue083139；狀態：提案與實作回驗閉環、PR #20 已合併、三家回答已驗通，已歸檔（2026-10-07）。
負責人2026-10-05原話：「批准」，承接本卡 contract-delta.md 四項契約擴充與相應接線實作。

## 首屏決策摘要

- 新增 Gemini 與 Claude 官方 SDK 轉接器／代價是兩個依賴與各家回應解析／由合成 HTTP 線路及故障負例證偽。
- 沿用 egress 的對話與純 metadata 入口／代價是每次對話先讀模型清單／由分類故障零出境、遮罩還原及架構負例證偽。
- 契約僅擴充 models／test 的供應商列舉與回應 provider／代價是批准前不能接上完整前端／由契約 schema 與 API 負例證偽。
- 前端加入 Gemini、Claude 選型與連線測試／代價是先選模型才可送出／由切換供應商的過期回應、只送當則與金鑰清空驗收證偽。
- 真模型與回答須本機網頁金鑰驗收／代價是本輪不能宣稱帳號可用／由實錄中 synthetic_transport 與未跑標記證偽。

矩陣落點：新增 M-035～M-039；既有 M-030～M-034 與 #16 的狀態保留。

## Why

負責人本次要求「看一下dev把其他兩個api雲端接上」，需求已證實。遠端 dev 已有 OpenAI，Gemini 與 Anthropic 金鑰可儲存，但對話轉接與模型選擇尚未提供。
第三問：產品現在需要三家雲端可選；探針依賴成本為兩個 SDK，實際版本與線路見原樣輸出，不假設帳號權限與延遲。

## What Changes

- 新增 Gemini generate_content 與 Anthropic messages.create，不串流、只送當則、固定官方目的地、不重試；模型清單動態取得。
- **BREAKING**：模型清單與連線測試接受 openai／gemini／anthropic；回應 provider 擴為既有 CloudProvider。完整差異在本卡 contract-delta.md，批准前不修改 contracts/。
- 維持既有錯誤碼、同源守門與金鑰庫；任何上游錯誤不回顯本體，日誌不含原文或金鑰。
- 前端擴充兩家選項、模型清單與設定頁連線測試，使用繁體中文名稱「Claude（Anthropic）」。

## Capabilities

### New Capabilities

- `additional-cloud-providers`：Gemini／Claude 的單則文字回答、模型清單、連線測試與安全邊界。

### Modified Capabilities

無；既有雲端規格仍在未歸檔 provider-adapters 卡，本卡不改其歷史提案。

## Impact

gateway providers、app、型別、架構測試，前端 App／api／SettingsPage、鎖檔與合成驗收。契約修改必須等負責人明確批准；不改資料庫 migration。

## 探針與事實實錄

知識時點：2026-10-05。對標官方 [Gemini 模型清單](https://ai.google.dev/api/models)、[SDK](https://github.com/googleapis/python-genai)、[Claude 模型清單](https://platform.claude.com/docs/en/api/models/list)、[SDK](https://github.com/anthropics/anthropic-sdk-python)。
指令：`uv run --project services/gateway --python 3.12 --with google-genai==2.28.0 --with anthropic==1.11.0 python probes/remaining_cloud_sdk_probe.py probes/results/2026-10-05-remaining-cloud-sdk.json`。
原樣輸出在 probes/results/2026-10-05-remaining-cloud-sdk.json：兩家 models_parsed=1、text_parsed=true、key_in_url=false；success_source=synthetic_transport。
探針首跑暴露 Anthropic 已使用 httpx2，傳 httpx.AsyncClient 會 TypeError；修正探針後退出 0。Gemini 使用 httpx，明確提供 client 以排除 SDK 預設環境代理。真雲端模型清單、付費回答及帳號效能未跑。
基線原樣：`git log -1 --oneline origin/dev` → `4c5291b Merge pull request #19 from yue083139/feat/openai-web-console`。

## 驗收與 follow-up

提案／實作各一輪紅隊與架構；先紅測試後實作；`make gate` 全量、前端 build、本機 HTTP 實錄。
真回答需使用者在本機設定頁填金鑰，不透過聊天；未跑不認綠。既有 #16 分類門檻 follow-up 主人 @yue083139，本卡不擴張先前豁免為新卡全量綠。

## 最新狀態（2026-10-07）

PR [#20](https://github.com/yue083139/hybrid_agent/pull/20) 已合併。PR [#21](https://github.com/yue083139/hybrid_agent/pull/21) 的產品驗收明載「使用者已打通三家金鑰與回答」，Claude 修復後真線路 HTTP 200；[issue #18 收尾紀錄](https://github.com/yue083139/hybrid_agent/issues/18#issuecomment-6033613050) 確認供應商接線已交付。據此完成 3.3、3.4 的交付與使用者實測任務；未補造逐個模型或所有錯誤案例的瀏覽器實錄，M-035／M-039 保留 partial。分類評估與 Gemini 搜尋條款處置仍由 @yue083139 承接。

本卡按已批准的交付範圍歸檔；前文為各階段歷史實錄，未跑與 FAIL 不回填為 PASS。
