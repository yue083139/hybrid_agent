# Claude 思考區塊相容修復（v0.1）

## Context

真線路回 end_turn 與 thinking/text 混合區塊；現行全 text 約束誤拒絕。SDK 與 HTTP 出境設定保持不變。

## Goals / Non-Goals

目標：完整回答僅呈現文字，思考區塊不得洩漏。
不涵蓋：思考摘要、工具執行、重試、增加預算、契約與分類變更。

## Decisions

### D1 按區塊白名單取文字

接受 text（text 為字串）、thinking（thinking 與 signature 為字串）、redacted_thinking（data 為字串）；忽略兩種思考內容，不轉型、不拼入答案。型別或必要欄位錯誤拒絕。只接受 end_turn，必須至少有非空文字。
屬取捨：按 SDK 區塊語意忽略思考，使新模型正常回答；不以模型名稱關閉思考，避免額外請求參數與模型特例。
證偽：`pytest -q services/gateway/tests/test_additional_cloud_provider.py -k anthropic_content`；修復前混合成功案例失敗，修復後全綠；永久合成探針修復前 PROVIDER_ERROR。

### D2 保留未知區塊與安全拒絕

工具、未知型別、缺欄位、無文字、非 end_turn、可見文字含完整金鑰均維持固定 PROVIDER_ERROR；思考即使含合成敏感標記或假金鑰，也只忽略且不得入日誌。
屬取捨：無工具能力時不可把工具或未知區塊當正常完成；保留拒絕部分答案，以免假成功。
證偽：既有 partial/tool/json/key 負例及新增思考負例；`pytest -q services/gateway/tests/test_additional_cloud_provider.py` 必須全綠。

### D3 出境與預算不變

不改 dispatch、風險、金鑰解密、請求 body、60 秒或 4096 tokens；修復只在收到已完成回應後擷取文字。
證偽：`pytest -q services/gateway/tests/test_architecture.py services/gateway/tests/test_egress_failclosed.py`；期待全綠與故障零出境。

## Risks / Trade-offs

截斷與逾時仍可能回 502 → 原負例不刪、不增加自動重試；既有分類 gate-eval 紅項仍歸 #16、主人 @yue083139。
SDK 可能寬鬆解析畸形區塊 → 明確驗證必要欄位型別，以合成 HTTP transport 驗收。

## Migration Plan

feature 分支先紅、實作、雙通道評審與門禁；負責人推送及終審後 PR 合 dev，再更新 dev-runtime。回退此修復即恢復原解析。沒有資料 migration。

## Open Questions

無。
