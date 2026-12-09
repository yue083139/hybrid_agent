## ADDED Requirements

### Requirement: 停用的雲端供應商零呼叫

gateway SHALL 讓使用者分別啟用或停用 OpenAI、Gemini、Claude。雲端目標為停用者時，`egress.dispatch`、`provider_metadata`、`probe_capabilities` MUST 在取用金鑰前拒絕，該家及其他任何雲端轉接器與本地回答的呼叫次數 MUST 為 0；`/v1/chat`、會話 chat、模型清單與連線測試 MUST 回 409 `PROVIDER_DISABLED`，不分風險等級，MUST NOT 自動改送其他供應商或本地模型。停用 MUST NOT 刪除或改動已存金鑰。

#### Scenario: 停用後單則對話
- **WHEN** `anthropic` 停用，使用者以 `target.provider=anthropic` 送 SAFE、SENSITIVE 或 HIGH_RISK 訊息到 `/v1/chat`
- **THEN** 回 409 `{"code":"PROVIDER_DISABLED"}`，三家轉接器與本地 `answer` 呼叫次數皆為 0

#### Scenario: 已存會話指向停用者
- **WHEN** 會話 `target.provider=openai` 且 `openai` 已停用，使用者於該會話送出
- **THEN** 該輪狀態為 `failed`、`error_code` 為 `PROVIDER_DISABLED`，任何轉接器呼叫次數為 0；會話 `target` 照預約記為本輪所選，gateway 不另行回寫、不自動改送

#### Scenario: metadata 也不出境
- **WHEN** `gemini` 停用後請求 `/v1/providers/gemini/models` 或 `/v1/providers/gemini/test`
- **THEN** 回 409 `PROVIDER_DISABLED`，模型清單轉接器呼叫次數為 0

#### Scenario: 停用不影響金鑰
- **WHEN** `openai` 停用後存入新金鑰，再重新啟用
- **THEN** 金鑰存入成功；重新啟用後連線測試以該金鑰進行，不需重貼

### Requirement: 控制設定的保存與讀取保守值

gateway SHALL 將控制設定存於資料目錄 `settings/` 下的獨立檔案並原子寫入（暫存檔先通過權限檢查再替換正式檔）；控制設定的初值 MUST 為不可用態，只有啟動載入成功才換成檔值或出廠值；PUT MUST 先寫檔成功才換用新值，寫入失敗 MUST 維持原值並回 503。檔案不存在 MUST 視為出廠值（三家啟用、連網搜尋開）。檔案存在但讀取失敗、路徑或權限檢查失敗、內容不符格式（鍵多或少、型別不符、版本不符）時 MUST 進入不可用態：三家一律視為停用、連網搜尋視為關，雲端入口回 503 `PROVIDER_CONTROLS_UNAVAILABLE` 且轉接器呼叫次數為 0，本地回答照常；不可用態下全量 PUT 成功即恢復。

#### Scenario: 損毀設定檔
- **WHEN** 設定檔為截斷 JSON、多一鍵、布林寫成字串或版本不符，gateway 啟動後收到雲端目標的 SAFE 訊息
- **THEN** 回 503 `PROVIDER_CONTROLS_UNAVAILABLE`，三家轉接器呼叫次數為 0；`target.provider=ollama` 的訊息照常本地回答

#### Scenario: 載入未執行
- **WHEN** 應用程式建立後未執行啟動載入（例如測試用戶端未進入生命週期）即收到雲端目標的 SAFE 訊息
- **THEN** 回 503 `PROVIDER_CONTROLS_UNAVAILABLE`，三家轉接器呼叫次數為 0

#### Scenario: 首次啟動
- **WHEN** 設定檔不存在
- **THEN** 三家可用、生成請求帶搜尋工具，行為與本卡前相同

#### Scenario: 寫入失敗
- **WHEN** PUT 時暫存檔權限檢查或替換檔案拋出例外
- **THEN** 回 503，GET 仍回原值，檔案內容不變

### Requirement: 控制端點

gateway SHALL 提供 `GET /v1/provider-controls` 與 `PUT /v1/provider-controls`；本體為 `web_search`（布林）與 `providers`（三家布林），全部必填、不收其他鍵。端點 MUST 套用既有同源防線、422 不回顯、`Cache-Control: no-store`。

#### Scenario: 全量覆寫
- **WHEN** PUT `{"web_search":false,"providers":{"openai":true,"gemini":false,"anthropic":true}}`
- **THEN** 回 200 與相同本體，之後 GET 與重啟後 GET 皆回相同值

#### Scenario: 缺鍵
- **WHEN** PUT 缺 `providers.gemini` 或多出未知鍵
- **THEN** 回 422，設定不變

### Requirement: 咽喉檢查不可繞過

`egress` 中凡呼叫雲端轉接器的函式 MUST 在呼叫前執行啟停檢查；三個出境入口的控制參數 MUST 為無預設值的必填參數。架構測試 MUST 守住此兩點，並以變異實錄證明刪除任一檢查或補上預設值會轉紅。

#### Scenario: 刪除檢查
- **WHEN** 移除 `provider_metadata` 內的啟停檢查呼叫
- **THEN** 架構測試判紅

### Requirement: 控制設定的稽核

控制設定變更與因停用或不可用而拒絕的請求 SHALL 各記一行稽核日誌，只含固定欄位（變更：搜尋開關與停用清單；拒絕：請求 id、錯誤碼、供應商）；MUST NOT 含使用者原文、標記片段、規則文字、金鑰或金鑰末四碼。

#### Scenario: 拒絕不留原文
- **WHEN** 停用 `openai` 後以含合成字面量的訊息與假金鑰觸發拒絕
- **THEN** 日誌全文不含該訊息字面量與金鑰字面量

### Requirement: 介面呈現停用與搜尋狀態

前端 SHALL 在設定頁提供三家啟用開關與連網搜尋開關；對話與會話的供應商選單 MUST 將停用者設為不可選並標「（已停用）」；目前選取或會話 `target` 指向停用者時 MUST 停用送出並提示改選，MUST NOT 自動改選；歷史訊息的目標已停用時，其重送鈕 MUST 停用並提示；MUST NOT 對停用者請求模型清單；讀取控制設定失敗時 MUST 將三家都視為停用並提示。

#### Scenario: 會話指向停用者
- **WHEN** 開啟 `target.provider=gemini` 的會話而 `gemini` 已停用
- **THEN** 送出鈕與該會話中以 `gemini` 為目標的歷史輪重送鈕皆不可按、顯示停用提示，且未發出模型清單或聊天請求

#### Scenario: 讀取失敗
- **WHEN** `GET /v1/provider-controls` 回 503
- **THEN** 三家選項皆不可選，並顯示雲端暫停提示
