# 網頁會話邊界

## Purpose

定義原單則及已批准持久會話的同源請求、歷史權威來源與瀏覽器儲存邊界。介面只顯示 gateway 的判定，不複製風險邏輯；訊息及金鑰不得在瀏覽器持久保存，會話資料僅由本機後端加密保存。

## Requirements

### Requirement: 逐則同源請求與分頁記憶體

既有單則流程 MUST 只送當則訊息與契約 target 到同源 /v1/chat，MUST NOT 送歷史或建立持久會話。新增批准會話流程 SHALL 只向本機同源會話 API 送當則、模型設定及請求控制欄位，歷史由 gateway 取回、重新判定及遮罩。兩種流程 MUST NOT 將對話內容或金鑰存入 localStorage／IndexedDB；模型 ID 偏好維持 cloud-model-tiers 批准的獨立行為。

#### Scenario: 含非 BMP 字元的片段
- **WHEN** gateway 回傳的片段位於 emoji 後方
- **THEN** 介面 MUST 按 Unicode 碼位標示本輪 message，不以 UTF-16 索引或歷史位置套用

#### Scenario: 恢復持久會話
- **WHEN** 使用者重開頁面並選取會話
- **THEN** 紀錄及該會話模型設定從本機 API 讀取，不依瀏覽器儲存訊息恢復
