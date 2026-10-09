## 背景

版本：v0.2

依 proposal.md。三家主力已以帳號真棧驗證文字、既有搜尋與 medium；目前契約只有模型 ID，沒有推理設定。原樣證據與官方文件對標見 verification.md。

## 目標與範圍

降低首次選取成本，保留手動覆寫。Ollama 選取沿用現有行為；主力策展不改本地風險分類模型。

## 決策與證偽

| 決策 | 理由與替代案 | 證偽欄 |
|---|---|---|
| 本機明確策展表記錄主力、優先序、文字／工具能力及推理設定；與帳號模型清單取交集 | 純字串排序不能推導相容性；全部自動視為主力會使清單再次膨脹 | 三家原樣探針均通過；任一模型不在帳號清單或永久探針失敗即證偽 |
| localStorage 依廠商只保存手選模型 ID，重新整理與切廠商時優先恢復有效偏好；儲存不可用時維持分頁操作 | 負責人 2026-10-10 要求瀏覽器儲存；選 localStorage 免隨 HTTP 請求傳送 cookie；不保存對話或金鑰 | `ModelSelection.test.tsx` 驗證跨掛載與切廠商恢復、只寫模型 ID、儲存不可用及載入期間停用送出 |
| gateway 驗證模型與強度組合，再透過 egress 交給轉接器 | 前端不能保證客戶端輸入有效；不允許任意上游參數透傳 | `test_model_selection.py` 驗證不支援組合拒絕與 OpenAI wire 參數；Gemini／Anthropic 實際 SDK payload 覆蓋仍屬 followup |
| 其他模型預設 slide 收合，收合內容退出 tab 順序，尊重 prefers-reduced-motion | 保留選擇且減少佔位；替代案為固定長清單 | `ModelSelection.test.tsx` 驗證 ARIA 展開及選擇；尚待負責人手動驗收焦點與動畫 |
| 保存的模型失效時允許回退同廠商主力 medium；沒有可用主力時明示狀態並等待手選 | 負責人 2026-10-10 明確放行主力回退；回退可能改變費用，但不跨廠商或提高主力推理強度 | `ModelSelection.test.tsx` 驗證失效偏好回退後送出 medium，以及無主力時禁止送出 |
| 能力探針僅在 medium 與搜尋均通過且無 failure 時退出 0 | 上游錯誤以安全 metadata 回傳，不能只檢查 outcome；缺欄位亦判失敗 | `test_model_capability_probe_cli.py` 驗證 429、單項失敗與缺欄位皆退出 1，成功退出 0 |

## 契約與部署

先以文件提出模型能力及選取設定契約草案，命名由批准稿決定；不在前端先創未批准欄位。新增欄位維持舊客戶端相容，沒有推理設定時維持原有語意。後端驗證與轉接器先落地，前端再接線；回滾前端時既有聊天仍可用。

## 風險與未決

- 已定稿：OpenAI `gpt-6.1-sol`／Responses `reasoning.effort="medium"`／14.032 秒／約 US$0.01853；Gemini `gemini-3.8-flash`／`thinkingLevel="medium"`／9.910 秒／約 US$0.00241；Anthropic `claude-sonnet-5-5`／`output_config.effort="medium"`／7.536 秒／約 US$0.03442。各為優先序 1，估算不含搜尋超額費、稅、快取或服務級別差異。
- 供應商模型、能力與價格會漂移；策展更新必須重跑永久探針，不以名稱或版本字串推論。
- 新模型未被策展時列其他區並註記未驗證；查無合格主力時提供手選，不宣稱已套 medium。
