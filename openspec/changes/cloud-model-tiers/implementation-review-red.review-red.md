一句話結論：有一個重要問題；重新載入清單期間可用舊模型省略預設推理強度送出，使主力模型行為退回舊語意。

發現 1｜重要  
  哪兒：`apps/web/src/App.tsx:47`、`apps/web/src/App.tsx:60`、`apps/web/src/App.tsx:111`  
  什麼錯：重新載入只清空模型 metadata，未清空目前模型；送出仍可用舊模型，但因找不到 metadata 而省略 `reasoning_effort`。  
  會怎樣：使用者在清單重新載入期間送出主力模型請求時，原應套用的 `medium` 不會送往供應商。  
  怎麼修：重新載入時清空目前模型，或在 metadata 未完成時停用送出，並新增「載入中不可送出舊主力」測試。  
  證據：`git grep -n "reloadModels\|default_reasoning_effort\|disabled={busy || !message.trim() || !targetModel}" -- apps/web/src` → 第 47 行只清 `models`、第 60 行依已清空的 `models` 查預設、第 111 行仍只以 `targetModel` 判斷；依執行環境限制，測試未實跑。

外包檢查：四條斷言都是可證偽陳述且有稿內落點；但「保留搜尋參數」對 Gemini、Anthropic 只有 helper 回傳值測試，未驗實際 SDK payload，屬後續覆蓋缺口。  
我查閱的檔案：指定 commit diff、`proposal-review.review-red.md`、`App.tsx`、`api.ts`、gateway 模型／出境／轉接器／端點、契約與相關測試。  
NOT CLEARED(0B/1M/0m)