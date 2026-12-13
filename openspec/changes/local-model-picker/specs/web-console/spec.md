## ADDED Requirements

### Requirement: 本地模型下拉選單

會話頁「會話模型 ID」與臨時對話「模型 ID」在供應商為 Ollama 時 MUST 以下拉選單呈現 gateway `/v1/local-models` 回傳的模型，MUST NOT 提供文字輸入。目前值不在清單時 MUST 仍列為選項並標示「不在本機清單」。清單載入中 MUST 顯示目前值，且 MUST NOT 因清單載入而另外停用送出（設定回應前的停用照既有「本地回答預設模型跟隨分類模型」規定）；讀取失敗時 MUST 顯示目前值、錯誤訊息與重新載入鈕。介面 MUST NOT 自行篩選或直接連線 Ollama。

#### Scenario: 選擇本機模型
- **WHEN** 使用者在臨時對話選 Ollama 並展開模型選單
- **THEN** 選項 MUST 等於 `/v1/local-models` 回傳的模型，且不出現文字輸入框

#### Scenario: 清單讀取失敗
- **WHEN** `/v1/local-models` 回 503
- **THEN** 選單 MUST 只含目前值，並顯示「無法讀取本機模型清單」與重新載入鈕
