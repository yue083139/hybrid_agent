# 設計：偏好回答語言 v0.2

## 對標（知識時點 2026 年中，訓練知識）
ChatGPT「自訂 ChatGPT」與 Claude「個人偏好」、Gemini「已儲存資訊」都把回答偏好（含語言）以系統層文字附在每次對話前，不改使用者訊息本身；Open WebUI 的「System Prompt」設定同。本卡取「系統層附帶、不改使用者訊息」，但句子由 gateway 寫死、只開放列舉，不讓使用者自由輸入（自由輸入已有 custom-instructions，需判定）。

## 探針（決策 D5 依賴倉外行為）
`probes/answer_language_probe.py`，本機 Ollama 0.40.22、qwen3:4b、think=false，每格兩回，只記統計不存原文。原樣輸出見 `probes/results/2026-12-13-answer-language-probe.txt`（只以存檔輪為證據）。存檔輪：NONE 繁中題 2/2 回簡體；ZH_HANT 兩題 4/4 為繁中（其一含 1 個簡體字判「混雜」）；ZH_HANS（簡寫）英文題 2/2、繁中題 1/2；ZH_HANS-繁寫 繁中題 0/2；EN 4/4。雲端三家未探（需金鑰且會出境），以實作後負責人實測補。語言句與相衝突自訂指示的先後效果未探，**不保證**後置的自訂指示能覆蓋語言句。

| 決策 | 內容 | 證偽 |
|---|---|---|
| D1 封閉列舉 | `language ∈ {NONE, ZH_HANT, ZH_HANS, EN}`；Pydantic `Literal` 驗證，422 不回顯輸入 | 任一非列舉值寫入成功；任一回應或日誌含句子以外的使用者字串 |
| D2 儲存 | 資料根下 `answer-language.json`＝`{"version":1,"value":<列舉>}`，上限 1024 位元組，原子寫入（另寫，`runtime_settings` 的列舉與檔名前綴寫死不可直接呼叫）；建構時（lifespan `load()` 前）值＝`NONE`、來源＝`FALLBACK`；檔不存在且資料根可用＝`DEFAULT`（取預設值 `NONE`）；讀不出或不合法＝`FALLBACK`，值取 `NONE` 並記一行固定警告；設定目錄不可用時（`settings_available` 為假，依 #61 storage-isolation 口徑；金鑰會話組失敗不影響本設定）PUT 回 503 `SETTINGS_UNAVAILABLE`、生效值不變。不設環境變數鎖定 | 設定檔內容非列舉時有任何句子附帶；寫入失敗時生效值已改 |
| D3 單點組裝 | `egress.dispatch(..., language: Literal["NONE","ZH_HANT","ZH_HANS","EN"] = "NONE")`，在 egress 內查常數表 `LANGUAGE_LINES`；`system = "\n\n".join(非空的 [語言句, 指示文字])`，兩者皆空則不帶 `system`；`/v1/chat`（`app.py:264`）與會話（`api/conversations.py:190`）兩條呼叫點都傳 `state.answer_language.current()`；固定句不進風險判定、注入偵測與分類請求；架構測試斷言 dispatch 的 system 只由常數表與 Attachment 組成 | 分類或注入偵測請求含固定句；只有一條呼叫點附帶；`instructions_status` 因語言句改變；dispatch 接受列舉以外的值 |
| D4 不改出境判定 | 固定句只在 dispatch 決定要回答（雲端或本機）時才附帶，不改任何路由：判定器故障時照現行（`risk.py` 判定失敗路由＝高危處置；`answers_locally` 對本地目標恆真），雲端零呼叫；改由本機回答時語言句照常附帶；BLOCK 零呼叫；指示被扣下（WITHHELD）時語言句仍附帶（固定句不含使用者內容） | 判定器故障無覆寫時任一雲端轉接器被呼叫；處置 BLOCK 且雲端目標時本機 `/api/chat` 被呼叫；語言句出現在使用者訊息欄 |
| D5 句子常數 | ZH_HANT「所有問題請以繁體中文回答，除了專業術語、名詞可使用原文。」；ZH_HANS 逐字等於探針 `probes/answer_language_probe.py:20` 之句（簡體字書寫，原始碼該行標 `zh-hant: allow`），測試比對兩處相等；EN「Answer all questions in English. Technical terms and proper nouns may keep their original form.」；屬取捨：句子是模型可見面，改字須走本檔 | 探針重跑時 ZH_HANT 對兩題合計照做率低於 3/4；ZH_HANS 常數與探針句不等 |
| D6 占位符 | 固定句不含 `〔遮罩_n〕` 形狀，與訊息、指示的還原表無交集；`restore()` 不需改。英文句可能誘使模型改寫占位符，真棧實錄 3.2 加「遮罩訊息＋EN」一題核還原 | 回答還原後出現被替換的固定句片段；EN 下遮罩訊息回答殘留未還原占位符 |
| D7 日誌 | 只記 `setting=answer_language old=<列舉> new=<列舉>` 與 fallback 原因碼；不記句子、檔案內容與路徑 | 日誌含句子或路徑 |
| D8 介面 | 設定頁新增「偏好回答語言」單選：不指定／繁體中文／簡體中文／英文；顯示 `source` 為 FALLBACK 時的提示；送出中停用、失敗顯示錯誤碼文案且保留原選擇 | 介面出現句子原文或可自由輸入 |

| D9 與自訂指示規格 | custom-instructions 規格「扣下時系統欄位為空／無 system 角色」改為「不含指示文字，可只含語言固定句」（MODIFIED 兩條需求）；`test_custom_instructions_egress.py` 中 `test_local_answer_withholds_high_risk_instruction` 與 `test_local_then_cloud_context_has_no_instruction` 斷言改為「system 為空或等於語言句，且不含機密詞」，並各加一個語言為 ZH_HANT 的參數化案例 | 語言非 NONE 時扣下的指示文字出現在任何呼叫參數 |
| D10 預設值 | `NONE`：未設定者與本卡前位元組相同（custom-instructions D6、`specs/egress-routing`「未附帶時呼叫不變」仍成立） | 未設定者的任一呼叫參數與快照不同 |

## v0.2 返修對照
| 發現 | 落點 |
|---|---|
| 紅隊 M1 判定器故障口徑與現行相反 | D4、`specs/egress-routing` 兩個判定器故障情境、tasks 1.3 |
| 紅隊 m2 dispatch 收任意字串 | D3 改收列舉、架構測試、tasks 1.2 |
| 紅隊 m3／架構 m 簡中句未寫死、比例口徑 | D5、探針段、proposal 決策 3 |
| 紅隊 m4 英文句改寫占位符 | D6、tasks 3.2 |
| 架構 M1 與 custom-instructions 規格衝突 | D9、`specs/custom-instructions` 與 `specs/egress-routing` MODIFIED、tasks 1.3 |
| 架構 M2 預設值成本寫反 | D10、proposal 決策 4 |
| 外包：後置指示可覆蓋 | 探針段改為「不保證」 |
| 外包：lifespan 前初值 | D2、proposal What Changes |

## 未決
- 預設值：定 `NONE`；若負責人要預設繁中，代價見 proposal 決策 4。不阻塞。
