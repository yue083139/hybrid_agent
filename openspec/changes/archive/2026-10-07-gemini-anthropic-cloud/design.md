# Gemini／Claude 雲端接線設計（v0.1）

## Context

基線已提供 OpenAI、Ollama、加密金鑰庫及同源網頁。新增兩家必須沿用分類鏈，任何分類故障不得發 metadata 或對話請求。
知識時點與官方對標見 proposal.md「探針與事實實錄」；原樣線路 JSON 是合成 transport，不能證明真帳號權限。

## Goals / Non-Goals

目標：三家雲端均可從既有網頁存金鑰、取模型、測連線、送當則文字並呈現路由。
不包含串流、多輪、工具、多模態、模型降級、重試、快取金鑰、分類調參或宣稱上游零保留。

## Decisions

### D1 官方 SDK 與固定網路邊界

新增鎖定 google-genai=2.28.0、anthropic=1.11.0；前者用 httpx、後者用既有 httpx2。固定 Gemini https://generativelanguage.googleapis.com（v1beta）、Anthropic https://api.anthropic.com；Gemini vertexai=False、明確傳入 api_key、同步與非同步 HTTP clients；兩者 trust_env=False、follow_redirects=False，不採用環境網址或帳號設定。
Anthropic max_retries=0；Gemini HttpRetryOptions(attempts=1)、automatic_function_calling.disable=True，不傳 tools。SDK 命名空間隔離日誌。每次呼叫結束關閉 SDK 與傳入 HTTP client；建構失敗也釋放已建立資源。
證偽欄｜屬取捨：官方 SDK 追蹤廠商 schema；代價是兩個依賴與各自 transport，探針首跑已揭露 httpx 不相容。實作以 hostile 環境、redirect、重試次數、SDK 日誌與關閉資源負例驗收。

### D2 模型清單與單則回答

每則雲端對話先用同一金鑰完整取模型清單，確認選型在清單才發 message。Gemini 模型 name 只接受 models/ 前綴後符合既有 ID 正規式者，去掉該前綴回 API；僅列 supported_actions 含 generateContent 的模型。Anthropic 使用 models.list 的 id；不寫死模型。分頁只取固定 models 端點，最多 20 頁，每頁最多 100 筆；超限或 token 重複回 PROVIDER_ERROR，禁止默默用截斷清單。
metadata 全程 10 秒、對話含清單全程 60 秒，沿用 max_output_tokens／max_tokens=4096。Gemini 僅接受單一 STOP candidate，排除 thought parts，只回非空文字；存在 function_call／非文字輸出拒絕。Anthropic 僅接受 end_turn 且全為 text blocks，拼接非空文字。拒絕截斷、空白、拒答、型別不符以及含完整金鑰的模型 ID 或回答。
所有上游錯誤含 401／429／5xx、timeout／解析失敗固定 PROVIDER_ERROR，不回上游本體，不輸出 SDK exception 日誌。
證偽欄｜屬取捨：每則讀清單以限制未經分類的 model 欄位出境；代價是額外請求與對不完整回答拒絕。探針已核 name／supported_actions／STOP／end_turn 與 JSON 線路；實作驗收分頁、無效選型零 POST 與各失敗型別。

### D3 egress 與故障零出境

沿用 dispatch 與 provider_metadata，轉接器不讀 vault／環境金鑰。SAFE 送當則，SENSITIVE 只送 masked 並本機還原；HIGH_RISK／判定故障只 LOCAL／BLOCK，雲端 metadata 與 POST 次數均為零。缺金鑰或庫故障亦零請求，沿用 409／503；上游錯誤 502。
架構守門新增 anthropic／google.genai 匯入限制，包含 import、from google import genai、from google.genai import types、相對及 literal 動態 import 的負例；只有 providers 可以匯入雲端 SDK，只有 egress 匯入 providers／vault_secret。
證偽欄｜可證偽：`uv run --project services/gateway pytest -q services/gateway/tests/test_additional_cloud_endpoints.py services/gateway/tests/test_additional_cloud_provider.py services/gateway/tests/test_architecture.py` 應末行 N passed；每家均涵蓋判定 exception／timeout／解析失敗零 GET／POST、敏感遮罩、本機還原。實跑與期望分列於 verification.md，不以期望值代實錄。

### D4 契約與前端

contract-delta.md 是本次精確契約草案；批准前不改 contracts/、gateway 契約型別及前端行為。批准後兩個 metadata 端點與回應 provider 改用既有 CloudProvider，契約版本升為 0.3.0；其餘 schema、422 不回顯及 Cache-Control:no-store 保留。
前端 provider 型別擴為 ollama 或 CloudProvider；切換清空模型、選型與錯誤；每次載入以取消旗標／請求身分防舊回應寫入，parser 必須驗證 provider 等於當次所選。設定頁三家均可測試連線；按鈕狀態與結果按該家隔離。欄位忙碌不可切換、不將 key／模型寫入瀏覽器儲存；只送當則。
證偽欄｜屬取捨：仍讓使用者手選模型；代價是多一步操作。契約測試核三家回應與未知供應商拒絕，前端測試核跨家舊回應、模型失敗重試、非空 body 拒絕、金鑰清空與只送當則。

### D5 驗收與交付

本卡跑全量 make gate 與 build，既有 #16 紅色如仍存在須附歸因呈負責人；不繼承另一卡的全量豁免。真金鑰只由使用者在本機網頁輸入，真模型清單、非空回答與 route 另錄，未跑保持 partial。不記錄原文、真模型回答或金鑰進倉。
證偽欄｜屬取捨：先完成合成探針與可審稿，再讓負責人批准契約；代價是批准前無完整功能。本卡不擅自推送或合併，負責人執行 push，feature PR 回 dev。

## Risks / Trade-offs

SDK 預設代理／自動呼叫／日誌可能違反出境邊界 → 明確傳入 transport 與設定並用負例證明；帳號配額未知 → 固定錯誤與本機真人驗收；模型清單仍不保證帳號可回答 → 連線測試文案限定「可讀模型清單」。

## Migration Plan

探針與四件套 → 提案雙通道 → 負責人批准契約 → 先紅驗收 → SDK／契約／前端實作 → 全量 gate 與本機 HTTP → 實作雙通道 → 負責人推送／PR／終審；回退 feature PR 即移除新功能，不需資料遷移。

## Open Questions

契約擴充已由負責人2026-10-05原話「批准」，採 contract-delta.md 原稿。真金鑰驗收未跑，不阻塞合成實作但阻塞聲稱真帳號成功。
