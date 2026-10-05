## 0 抬頭
評審對象＝openspec/changes/provider-adapters四件套 @ v0.2；基線dev 62b27b26b18215543fcfaad786e4c01b4e25f409；本輪569eca2，自己git show。
通道＝arch；約束＝唯讀、禁改檔與雲端／模型呼叫；主代理統一執行真棧。知識時點2026-10-05。

## 1 範圍
本輪全卡掃：四件套、SDK探針實錄、既有egress／前端／金鑰／來源邊界與門禁現狀。本卡至今全卡掃次數＝0。其他既有卡僅作依賴上下文，不重開其評審。

## 2 斷言清單
A-1 | 結論＝官方SDK、固定OpenAI目的地、禁代理與redirect、store=false、非串流／不重試，可保留既有出境決策 | 稿內落點＝openspec/changes/provider-adapters/design.md:15「D1」 | 理由＝SDK轉接不改分類，固定目的地與錯誤收斂 | 已自對碼＝openai3.24.0／httpx2 2.13.1；models_parsed1、output_text_parsed=true，GET /v1/models與POST /v1/responses；全零假金鑰401 AuthenticationError | 請證偽。
A-2 | 結論＝對話只經dispatch，metadata無message並只經egress，唯egress可取金鑰／匯入providers | 稿內落點＝design.md:21「D2」 | 理由＝模型清單不攜使用者內容，保留唯一模組咽喉 | 已自對碼＝現有app呼叫dispatch、egress匯入get_secret與call_provider，providers目前RuntimeError stub；architecture負例固定egress匯入邊界 | 請證偽。
A-3 | 結論＝前端動態選模型，不假設全部ID支援文字；無金鑰、錯誤、過期清單有固定互動 | 稿內落點＝design.md:34「D4」 | 理由＝不寫死API模型ID，非文字模型可重選 | 已自對碼＝SDK models_parsed=1；原前端只有Ollama且模型qwen3:14b；本卡驗收先紅，尚未實作／報通過 | 請證偽。
A-4 | 結論＝#16門檻按負責人原話移follow-up，真回答未跑不認綠；runtime故障高危與遮罩保留 | 稿內落點＝design.md:40「D5」；docs/decisions/owner-2026-10-05-openai-first.md:4「原話」 | 理由＝按照最新owner優先交付操作流程，誠實保留實錄 | 已自對碼＝#16實錄180/180 FAIL、original_sensitive_safe4、residual_exposed1；新SDK成功源synthetic_transport、live_answer未跑 | 請證偽。

## 3 上輪藥方落點
無，本卡第一次提案評審；SDK成功與真回答未混淆。引用全集自行git grep -- :/；新檔已提交，.env不入庫不得印真金鑰。

## 4 有意不改
分類模型／提示／閾值、原180筆、金鑰加密庫、/v1/chat與原錯誤enum保持；#16紅色不改成綠色。其他雲端轉接與串流／歷史／能力過濾follow-up主人@yue083139。

## 5 未決呈裁
無，最新owner批准方向與API契約；真金鑰待網頁輸入，真人成功未認綠，不外包規格選擇。

## 6 退出條件
0阻斷／重要；只找產品行為錯、安全漏洞與契約違背。覆蓋／文件改善進follow-up主人@yue083139。輪次上限依CLAUDE.md，觸頂只淨回歸／原修復失效／假綠可阻塞。

## 7 返回格式
一句結論；每發現五行哪兒file:line／什麼錯／後果／修法／指令與輸出；外包檢查、查閱檔案；末行CLEARED或NOT CLEARED(nB/nM/nm)。未跑不能認綠。

## 8 預算
讀取面四件套＋門禁現狀＋必要既有邊界＋569eca2探針。50行內；續用既有同通道，新的provider-adapters對象，不告知其他通道結論。
