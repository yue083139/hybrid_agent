## 0 抬頭
評審對象＝openspec/changes/cloud-model-tiers/{proposal.md,design.md,specs/cloud-model-selection/spec.md,tasks.md,contract-delta.md} @ v0.2（五件抬頭版本一致）
基線＝dev 3b330af；本輪 commit＝BASE..HEAD（評審員自己 git show，不看我的描述）
通道＝紅隊；不告知輪次、不告知其他通道結論
約束＝禁改工作樹；禁跑會呼叫雲端 API 的指令（門禁由主 agent 統一真跑並附輸出）
知識時點＝2026-10-07

## 1 範圍
本輪＝全卡掃：五件套＋探針安全門禁現狀
本卡至今全卡掃次數＝0

## 2 斷言清單
A-1 | 結論＝主力策展表與帳號模型清單取交集，未策展模型預設歸其他區 | 稿內落點＝openspec/changes/cloud-model-tiers/design.md:15 | 理由＝名稱與版本不能證明文字、搜尋及推理能力 | 已自對碼＝三家真棧結果 medium 與搜尋均 passed | 請證偽
A-2 | 結論＝切換廠商自動選最高優先主力 medium，同廠商重載保留仍有效覆寫 | 稿內落點＝openspec/changes/cloud-model-tiers/design.md:16 | 理由＝降低首次操作但不抹除使用者選擇 | 已自對碼＝驗收已落 ModelSelection.test.tsx 的預設、覆寫、重載與競態 | 請證偽
A-3 | 結論＝gateway 驗證模型與強度組合，禁止任意上游參數透傳 | 稿內落點＝openspec/changes/cloud-model-tiers/design.md:17 | 理由＝前端輸入不可信且三家參數語意不同 | 已自對碼＝契約草案定義支援集合與非法組合拒絕 | 請證偽
A-4 | 結論＝其他模型預設 slide 收合並退出 tab 順序，尊重 reduced motion | 稿內落點＝openspec/changes/cloud-model-tiers/design.md:18 | 理由＝減少清單佔位且維持可及性 | 已自對碼＝驗收已落鍵盤、焦點、ARIA 與動畫設定 | 請證偽
A-5 | 結論＝預設失效時明示等待重選，不跨廠商、不自動加價或替換封存模型 | 稿內落點＝openspec/changes/cloud-model-tiers/design.md:19 | 理由＝帳號權限與能力會漂移，靜默替換會改變成本與資料去向 | 已自對碼＝spec 含無主力與策展主力不在清單負例 | 請證偽

## 3 上輪藥方落點
ProviderModel 未接現行 schema → `contract-delta.md` 明列新增具名 schema 並將 `ProviderModels.models.items` 改 `$ref` → OpenSpec 13 passed、0 failed
Ollama 強度語意缺口 → `contract-delta.md` 明定非 null 固定 422 並列驗收 → `git diff --check` 無輸出
支援集合未定 → `contract-delta.md` 寫死三家恰為 `[medium]`，low／high 本版不得回傳或接受 → 三家 medium 真棧 passed
Gemini 429 原樣缺口 → `probes/results/*gemini-429-attempt-{1,2}.json` → 兩檔只含安全 metadata 與 429
ARIA／焦點情境不足 → `specs/cloud-model-selection/spec.md` 補鍵盤收合與焦點移轉 → `git diff --check` 無輸出

## 4 有意不改
contracts/openapi.yaml | 契約草案尚待本輪雙通道與負責人批准，不得先改凍結契約
apps/web 與 gateway 產品程式 | task 0.3 尚未批准，不進產品實作

## 5 未決呈裁
無

## 6 退出條件
本輪放行判據＝0 阻斷；重要項全部有稿內落點
輪次上限按 CLAUDE.md 分檔表，觸頂即停；上限後只有「淨回歸／使原修復失效／假綠掩蓋原病」三類可阻塞，其餘進 followup

## 7 返回格式
一句話結論；每條發現五行：哪兒（file:line）／什麼錯／會怎樣（具體後果）／怎麼修／證據（指令 → 輸出）；
編號與符號只進「哪兒」「證據」兩欄，術語首現即解釋；「外包檢查」：指出 §2 哪條其實是問句或稿內無落點；「我查閱的檔案」；
末行 CLEARED / NOT CLEARED(nB/nM/nm)（B＝阻斷 M＝重要 m＝次要）。

## 8 預算
讀取面＝全卡掃：五件套＋探針安全門禁現狀
返回長度＝60 行上限
續用還是新起＝新起；首次提案評審且需與作者會話隔離
