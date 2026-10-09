# 雲端模型分組與主力預設

版本：v0.2

檔位：S（推理設定需擴充凍結契約）；主人：@yue083139；狀態：提案雙通道閉環、契約 v0.2 已批准、task 1～2 實作完成；task 3.1 負責人介面驗收待完成，實作評審與 2026-10-10 返修回驗閉環、gate-pr 全綠；task 3.2 全量門禁未綠，依負責人裁定既有 gate-eval issue 暫不阻塞。
評審閉環否：是（紅隊＋架構皆 CLEARED）；測試與門禁綠否：見 verification.md。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-070、M-071、M-072，初始 uncovered。

1. 選主力／其他模型兩區，其他模型預設滑動收合／代價：多一層展開／屬介面取捨。
2. 選廠商後自動套主力＋medium／代價：維護能力表／可被實際請求未帶推理設定證偽。
3. 選帳號可用清單與本機策展表交集／代價：新模型須更新表／可被選中不存在或非文字模型證偽。
4. 選已驗證主力為 `gpt-6.1-sol`、`gemini-3.8-flash`、`claude-sonnet-5-5`／代價：新模型須另跑同等探針／可被帳號清單或真棧失敗證偽。

負責人 2026-10-10 裁定：「gate-eval是issue還未解決的問題先放，返修p2後合入」；另要求瀏覽器儲存模型選擇，並裁定「若保存的模型失效預設可以用主力模型(放行)」。既有 gate-eval 仍列紅，不改分類規則或評估門檻。

## Why

負責人本次明確要求減少模型清單佔位，選好廠商即可直接使用主力模型的 medium 設定。現有清單需手動選模型，且沒有推理強度欄位；需求、三家能力、延遲與 token 成本均已有真棧證據。

## What Changes

- OpenAI、Gemini、Anthropic 各有主力模型區與「其他模型（封存）」區；archive 指模型分組，不是刪除模型。
- 主力策展表目前各一個、優先序均為 1：OpenAI `gpt-6.1-sol`、Gemini `gemini-3.8-flash`、Anthropic `claude-sonnet-5-5`。其他帳號可用模型先列其他區，未經同等探針不得自動升為主力。
- 主力區常駐，其他區以垂直 slide 展開／收合，預設收起且不佔清單高度；支援鍵盤、焦點管理與減少動態效果設定。
- 使用 localStorage 依廠商保存手選模型 ID；重新整理或切換廠商時優先恢復仍可用的選擇，未保存或已失效時允許回退至該廠商帳號可用的主力 medium；沒有主力時等待手選。只保存模型偏好，不保存對話或金鑰；瀏覽器禁止儲存時沿用分頁內選取。
- medium 是推理設定，不另造帶 medium 後綴的模型 ID；Gemini／Anthropic 的映射逐模型探針確認。
- 無合格主力時明示不可用，保留其他區供手選；不偷偷改用封存模型、其他廠商或較高強度。
- 草擬模型能力與推理設定的契約增補，經負責人批准後才改 `contracts/`；保留既有風險判定、遮罩、搜尋工具及只經 egress 出境的約束。

## Capabilities

### New Capabilities

- `cloud-model-selection`：模型分組、可用主力預設、推理設定與選取失敗處理。

### Modified Capabilities

無；既有風險與搜尋規格約束繼續適用。

## Impact

前端模型控制、gateway 模型 metadata／轉接器、聊天與模型清單契約、驗收矩陣。依賴既有三家供應商接線；已落地批准契約與產品實作，task 3 收尾尚未完成。

## 驗收與開工條件

| 驗收 | 計畫指令 | 期望輸出 |
|---|---|---|
| 分組、收合、切廠商自動預設、手動覆寫與競態 | `npm --prefix apps/web test -- ModelSelection.test.tsx` | Tests passed，0 failed |
| medium 真正傳入三家請求；錯誤不洩漏金鑰 | `uv run --project services/gateway pytest -q services/gateway/tests/test_model_selection.py` | passed；無不支援欄位送出 |
| 判定故障不出境 | `uv run --project services/gateway pytest -q services/gateway/tests/test_egress_failclosed.py` | passed；雲端呼叫 0 次 |
| 合併態驗證 | `make gate` | 所有目標退出 0，評估集通過 |

task 1 紅測試與未實作失敗輸出已保存；task 2 實作與 `gate-pr` 已通過。task 3.1 尚待負責人介面操作確認及成本證據補齊；task 3.2 須完成 S 檔雙通道實作評審與合併態 `make gate`。
