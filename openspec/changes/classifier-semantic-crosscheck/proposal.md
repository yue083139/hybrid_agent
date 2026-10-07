# 單向語意交叉驗證提案（v0.3）

負責人2026-10-05最新裁定：「16門檻記為follow-up，優先接線前端，API契約審批通過，雲端先實作OPENAI」。本卡完整180筆門檻與規則誤擋改為#16 follow-up，主人@yue083139；保留FAIL實錄與原門檻值，接線可先推進，故障高危／零出境不變。

檔位：S；主人：@yue083139；卡：https://github.com/yue083139/hybrid_agent/issues/16；狀態：負責人已批准方向與契約新增，提案評審已閉環、實作已評審、完整驗收FAIL已裁follow-up、先接線。

負責人裁定（2026-10-05）：對完整四件套與 `SEMANTIC_RULE` 新增的確認，回覆原文「批准新提案」。

## 決策摘要

- 保留 4B 原有完整提示與判定，不採用繁中提示候選；代價是已知模型漏判仍須另一層攔截，以完整安全門禁證偽。
- 新增只升高危的本地語意訊號：具體合約條件、未公開公司資料、未遮罩個資；代價是可能誤擋，以獨立開發樣本與 SAFE 誤擋 ≤ 20% 證偽。
- 在遮罩文字判訊號，不移除未辨識內容，不改實際出境文字；代價是規則辨識不完備，以殘留零放行與長文門禁證偽。
- 新增 `SEMANTIC_RULE` 原因碼明示規則來源；代價是凍結契約及前端列舉更新，須負責人明確批准，不能冒用 `MODEL_FLAGGED`。

矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-055；既有 M-053 保持未通過，完整門禁全綠後才可採用。

## Why

使用者要完成輕量模型，再補齊 draft PR，做到開網頁、填金鑰、看回答。模型提示補強雖開發72/72，正式180仍FAIL且英文EH07回歸；原卡已用完既定評審，保留失敗實錄交負責人裁，不追加調參或評審。

## What Changes

- 回到模型選型已凍結的原完整分類提示（826950d）；未命中規則的請求照原完整鏈，不降低其分級。
- 新增純本地、只升高危的語意規則，訊號與精確候選見 design；故障高危、雲端零呼叫。
- **BREAKING**：`contracts/openapi.yaml` 的 ReasonCode 增加 `SEMANTIC_RULE`；gateway、前端解析及繁中原因文案同步。不新增端點、欄位、category、span type 或 migration。
- 契約未批准前僅寫提案與獨立探針，不修改契約或正式程式。

## Capabilities

### New Capabilities

- `classifier-semantic-crosscheck`：遮罩後語意訊號與單向分級。

### Modified Capabilities

無；未歸檔風險卡的安全門檻與凍結契約變更單獨呈批。

## Impact

gateway 風險規則、契約原因碼、前端解析與顯示、永久零出境測試。依賴 `classifier-model-size`、`risk-gate-mvp`；整合前端 `web-console-phase2` 的 enum。金鑰庫與雲端轉接器已由 PR #19／#20 接通；完整安全門檻仍為 #16 follow-up。

## 已有證據與採用門檻

純規則開發探針源碼0346ee9：`probes/semantic_rule_probe.py --output probes/results/2026-10-05-semantic-rule-dev.json`。原樣輸出 `completed=20, correct=20, model_calls=0, cloud_calls=0`；僅驗證規則原型，不能證明完整模型安全或所有內容不漏判。

v0.2依架構藥方收窄診斷／薪資條件，排除純遮罩與概念；新增6例負例後新實錄26/26，舊實錄保留。契約批准範圍仍只有SEMANTIC_RULE新增。

提案／實作雙通道與先紅驗收已完成；完整門檻仍FAIL，依最新負責人裁先接線、未達門檻列#16 follow-up，不改標註或門檻、不假稱全綠。歷史段落的「不採用」為最新裁定前狀態。

## 正式實作結果

98a746e候選：gate-pr退出0（gateway161／ops67／前端17 passed），實作雙通道CLEARED；完整180筆退出1，召回94.85%、原文敏感SAFE4、殘留放行1、遮罩可出境76.67%。英文敏感SAFE0、短文P95=2.010秒、單塊P95=3.569秒。保持draft，不採用，不調整標註或門檻；實錄與待修項目交負責人裁。原14B／16K載入狀態已還原，隔離服務已停止。

## 最新狀態（2026-10-07）

實作已由 PR #19 合併，負責人裁「19可合」；#16 仍 OPEN，完整 180 筆評估未通過。本卡保留 active，不因整合交付認定安全門檻通過；tasks 3.3 更新為實際整合方式，3.2 保留驗收閉環待辦。
