# 設計：偏好回答語言 v0.1

## 對標（知識時點 2026 年中，訓練知識）
ChatGPT「自訂 ChatGPT」與 Claude「個人偏好」、Gemini「已儲存資訊」都把回答偏好（含語言）以系統層文字附在每次對話前，不改使用者訊息本身；Open WebUI 的「System Prompt」設定同。本卡取「系統層附帶、不改使用者訊息」，但句子由 gateway 寫死、只開放列舉，不讓使用者自由輸入（自由輸入已有 custom-instructions，需判定）。

## 探針（決策 D5 依賴倉外行為）
`probes/answer_language_probe.py`，本機 Ollama 0.40.22、qwen3:4b、think=false，每格兩回，只記統計不存原文。原樣輸出見 `probes/results/2026-12-13-answer-language-probe.txt`；先前同腳本另跑一輪（未存檔）NONE 繁中題 1/2 簡中、ZH_HANS（繁寫）繁中題 0/2，與存檔輪一致。雲端三家未探（需金鑰且會出境），以實作後負責人實測補。

| 決策 | 內容 | 證偽 |
|---|---|---|
| D1 封閉列舉 | `language ∈ {NONE, ZH_HANT, ZH_HANS, EN}`；Pydantic `Literal` 驗證，422 不回顯輸入 | 任一非列舉值寫入成功；任一回應或日誌含句子以外的使用者字串 |
| D2 儲存 | 資料根下 `answer-language.json`＝`{"version":1,"value":<列舉>}`，上限 1024 位元組，原子寫入（同 `runtime_settings.write_atomic` 作法）；檔不存在且資料根可用＝`DEFAULT`（取預設值）；讀不出或不合法＝`FALLBACK`，值取 `NONE` 並記一行固定警告；資料根不可用時 PUT 回 503 `SETTINGS_UNAVAILABLE`、生效值不變。不設環境變數鎖定 | 設定檔內容非列舉時有任何句子附帶；寫入失敗時生效值已改 |
| D3 單點組裝 | `egress.dispatch(..., language=None)`：`system = "\n\n".join(非空的 [語言句, 指示文字])`，兩者皆空則不帶 `system`；`/v1/chat` 與會話兩條呼叫點都傳入 `state.answer_language.line()`；固定句不進風險判定、注入偵測與分類請求 | 分類或注入偵測請求含固定句；只有一條呼叫點附帶；`instructions_status` 因語言句改變 |
| D4 不改出境判定 | 固定句只在 dispatch 決定要回答（雲端或本機）時才附帶；BLOCK、判定器故障且無覆寫時零呼叫照舊；指示被扣下（WITHHELD）時語言句仍附帶（固定句不含使用者內容） | 判定器故障無覆寫時任一轉接器或本機 `/api/chat` 被呼叫；語言句出現在使用者訊息欄 |
| D5 句子常數 | ZH_HANT「所有問題請以繁體中文回答，除了專業術語、名詞可使用原文。」；ZH_HANS 以簡體字書寫同義句（含「即使提問使用繁體中文也要改用簡體中文」），該行標 `zh-hant: allow`；EN「Answer all questions in English. Technical terms and proper nouns may keep their original form.」；屬取捨：句子是模型可見面，改字須走本檔 | 探針重跑時 ZH_HANT 對兩題照做率低於 3/4 |
| D6 占位符 | 固定句不含方括號占位符形狀，與訊息、指示的還原表無交集；`restore()` 不需改 | 回答還原後出現被替換的固定句片段 |
| D7 日誌 | 只記 `setting=answer_language old=<列舉> new=<列舉>` 與 fallback 原因碼；不記句子、檔案內容與路徑 | 日誌含句子或路徑 |
| D8 介面 | 設定頁新增「偏好回答語言」單選：不指定／繁體中文／簡體中文／英文；顯示 `source` 為 FALLBACK 時的提示；送出中停用、失敗顯示錯誤碼文案且保留原選擇 | 介面出現句子原文或可自由輸入 |

## 未決
- 預設值：傾向 ZH_HANT（探針 NONE 時繁中提問 3/4 回簡體），不阻塞，呈負責人。
