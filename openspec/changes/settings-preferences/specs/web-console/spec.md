## ADDED Requirements

### Requirement: 介面偏好鍵通則
前端 SHALL 只把經批准卡登記、以 `hybrid-agent.` 為前綴的介面偏好鍵寫入 localStorage。任何偏好鍵的值 MUST NOT 含對話內容、模型回答或金鑰；儲存不可用時 MUST 只在本分頁生效且不得中斷操作。各鍵的值格式與讀取驗證由登記卡定義：模型 ID 鍵 `hybrid-agent.model.*` 照 cloud-model-selection 規格自身的驗證（存原字串模型 ID），不受本卡 JSON 規則約束。

#### Scenario: 模型 ID 鍵不受介面偏好格式約束
- **WHEN** `hybrid-agent.model.openai` 存有合法模型 ID 原字串
- **THEN** 前端 MUST 依 cloud-model-selection 規格恢復該模型，MUST NOT 因其不是 JSON 物件而丟棄

### Requirement: 介面偏好鍵 hybrid-agent.ui-preferences 的格式
本卡登記 `hybrid-agent.ui-preferences`，值為 JSON 物件，只含七個列舉或布林欄位。讀取時原字串超過 1024 字元、解析失敗或不是物件 MUST 全部回預設；單欄不在白名單 MUST 只讓該欄回預設；寫入 MUST 只序列化白名單欄位。

#### Scenario: 單欄越界
- **WHEN** 儲存值為 `{"theme":"neon","fontSize":"large"}`
- **THEN** 主題 MUST 為預設深色，字級 MUST 為大

#### Scenario: 解析失敗
- **WHEN** 儲存值不是合法 JSON
- **THEN** 七項偏好 MUST 全為預設，頁面 MUST 正常呈現

### Requirement: 介面偏好
設定頁 SHALL 提供「介面」區塊，可設定：本地思考預設展開或收合、主題（跟隨系統／淺色／深色）、訊息字級（小／中／大）、送出鍵（Enter 或 Ctrl＋Enter）、收到回答自動捲到底、程式碼區塊自動換行、會話欄預設展開或收合，變更 MUST 即時生效。未保存偏好時 MUST 等同現況：思考收合、深色、中字級、Ctrl＋Enter 送出、不自動捲動、程式碼換行、會話欄展開。輸入法組字中按 Enter MUST NOT 送出。淺色與深色主題下文字與其底色對比 MUST ≥ 4.5:1，含紅黃標示。

#### Scenario: 組字中按 Enter
- **WHEN** 送出鍵為 Enter 且輸入法正在組字時按下 Enter
- **THEN** 訊息 MUST NOT 送出

#### Scenario: 淺色主題可讀
- **WHEN** 使用者選淺色主題
- **THEN** 所有文字、按鈕、風險徽章與紅黃標示與其底色的對比 MUST ≥ 4.5:1
