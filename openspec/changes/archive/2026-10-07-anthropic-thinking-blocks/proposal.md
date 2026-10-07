# Claude 思考區塊相容修復（v0.1）

檔位：S；主人：@yue083139；基線：dev eeebf0bfc20a6693c4a28df4ce7d03165114e61e。

## 首屏決策摘要

- 接受完整回答內的 thinking／redacted_thinking，但只回 text／代價是額外型別分支／由合成混合區塊驗收證偽。
- 未知區塊、工具、截斷與空文字仍拒絕／代價是不能呈現部分回答／由故障負例證偽。
- 保留既有 egress、金鑰保護、60 秒與 4096 tokens／代價是長答仍可能失敗／由架構、故障零出境與既有截斷負例證偽。

矩陣落點：新增 M-056，Claude 混合思考與文字只呈現文字，無文字或非法區塊拒絕。

## Why

使用者回報 Sonnet 5.5 無法回答，而其他模型成功。真線路診斷重現上游 end_turn、content=[thinking,text]，gateway 卻回 502；現行程式把所有非 text 區塊拒絕。產品現在需要已接線模型正常回答；需求已證實，不新增依賴或付費重試。

## What Changes

- Claude 回應解析區分 text、thinking、redacted_thinking，後兩者不進答案、日誌或回應契約。
- 新增永久合成探針與混合區塊、缺欄位、未知區塊、空文字、金鑰回顯的負例。
- 不改 API 契約、migration、雲端請求、模型預設或分類口徑。

## Capabilities

### New Capabilities

- `anthropic-text-extraction`：完整 Claude 回應按區塊型別擷取文字並排除思考內容。

### Modified Capabilities

無；additional-cloud-providers 尚在另一未歸檔卡，本卡以新能力補充，不重寫歷史規格。

## Impact

providers.py 的 Claude 回應分支、合成測試、探針與驗收矩陣。原 gemini-anthropic-cloud design D3「全為 text blocks」保留歷史決策，由本卡取代 Claude 解析部分。

## 對標與實錄

知識時點：2026-10-05。官方 https://platform.claude.com/docs/en/models/sonnet-5-5/migration-guide 說明預設 adaptive thinking、可能回 thinking blocks，範例按 type 讀取 text；本卡沿用按型別擷取、不輸出思考。
真線路診斷已先跑，原樣輸出存 probes/results/2026-10-05-sonnet-thinking-before.json，只含模型、狀態與區塊型別，不含原問題、回答或金鑰：5.5 gateway_status=502、stop_reason=end_turn、block_types=[thinking,text]；4.6 gateway_status=200、block_types=[text]。
合成探針指令：`python probes/anthropic_thinking_probe.py`；修復前預期 outcome=PROVIDER_ERROR，修復後預期 outcome=success、thinking_excluded=true。

## 最新狀態（2026-10-07）

PR [#21](https://github.com/yue083139/hybrid_agent/pull/21) 已合併，終審原話「合入dev」，雙通道均 CLEARED，真 HTTP 修復由 502 轉 200。後續 PR #22／#23 的 dev 重啟及網頁實錄已包含本修復，2.5 已完成。主規格已於 PR #23 同步思考與搜尋區塊例外，本次不以舊 delta 覆蓋。

本卡按已批准的交付範圍歸檔；前文為各階段歷史實錄，未跑與 FAIL 不回填為 PASS。
