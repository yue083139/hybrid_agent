# 本機模型選單旁加「探索其他模型」，開 Ollama 模型庫 v0.2

檔位：B（使用者可感知的介面行為；純瀏覽器端固定外連，不帶任何使用者內容，不碰出境、憑證、風險口徑，不改 `contracts/`，不新增請求或儲存鍵）；主人：@yue083139；狀態：提案 v0.2（提案輪架構 CLEARED 0B/0M/2m，兩條次要已落：決策 3 條號、決策 1 說明補清單篩選；rel 補 nofollow 對齊 `ChatResult.tsx` 既有外連）。
負責人 2026-12-13 原話：「可以新增一個explore other models然後跳轉到ollama的模型下載選單」「local-model-picker看一下有沒有辦法跳轉到ollama模型下載選單」。
疊在 `local-model-picker` 之上；該卡先合。

1. 選「`LocalModelSelect`（會話頁與臨時對話共用）在『重新載入本機模型』旁加連結『探索其他模型』，指向寫死的常數 `https://ollama.com/search`，`target="_blank" rel="noopener noreferrer nofollow"`；下方說明『在 Ollama 程式內下載，或執行 ollama pull 模型名稱；下載後按「重新載入本機模型」。雲端模型與僅向量化的模型不會出現在清單。』」（清單篩選見 `local-model-picker` D2）（對標 Open WebUI 模型管理頁連到 Ollama 模型庫；知識時點 2026 年中，訓練知識）／代價是使用者要自己回來按重新載入／可被「連結網址來自 gateway 回應或使用者輸入」或「點擊後原分頁被導走」證偽。
2. 不採用「`ollama://` 深層連結直接開 Ollama 桌面程式的下載選單」：本機 Ollama 0.40.22 雖註冊 `ollama:` 協定，程式檔內找不到任何可用路徑，無文件可循（探針 `probes/results/2026-12-13-ollama-explore-link-probe.txt`）；不知道的路徑只會開出空白程式或錯誤／可被「官方文件公布可用路徑」推翻，屆時另卡。
3. 不採用「介面內直接下載模型（gateway 代呼 `/api/pull`）」：會讓 gateway 新增對外下載能力並改契約（`local-model-picker` D4 證偽欄與 `openspec/changes/local-model-picker/tasks.md:10`「不呼叫 `/api/generate`／`/api/chat`／`/api/pull`」），屬 S 檔，列 followup。
4. 連結 `rel` 含 `noreferrer`：不送 Referer，外站看不到本機網址與頁面路徑；連結只是導覽，不改變任何本機狀態／可被「`rel` 缺 `noreferrer` 或 `noopener`」證偽。對標 Open WebUI 屬訓練知識，未附原樣輸出，僅作參考不作依據。

探針：`https://ollama.com/search` 與 `/library` 皆回 200（原樣輸出見上述探針檔）。
矩陣落點：`eval/acceptance/matrix.yaml` 新增 M-215。

## Why
`local-model-picker` 只列本機已下載的模型；想換模型的人不知道去哪找、怎麼下載。

## 產品現在要不要（merge 第三問）
負責人原話提出（證實需求）。成本：一個連結與一行說明，無新依賴、無新請求、無新儲存鍵。

## 有意不改（followup，主人 @yue083139）
- 介面內下載模型與進度（S 檔，需契約）。

## What Changes
- 改 `apps/web/src/LocalModelSelect.tsx`、`App.css`；新增 `LocalModelExplore.test.tsx`。

## Impact
- web-console 規格新增「探索其他本機模型」需求。
