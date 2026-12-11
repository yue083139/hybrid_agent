# 設計：local-model-picker v0.2

## 探針實錄（提案准入第 3 條）

指令：`uv run --project services/gateway python probes/ollama_local_models_probe.py`；原樣輸出存 `probes/results/2026-12-11-ollama-local-models.txt`，節錄：

```
status: {"cloud": {"disabled": true, "source": "both"}}
{"name": "twil-8b:q3_k_m", "id_ok": true, "remote_host": null, "remote_model": null, "format": "gguf", "model_info": true, "capabilities": ["tools", "thinking", "completion"], "parameter_size": "8.79B"}
{"name": "hf.co/prithivMLmods/TwIL-8B-GGUF:Q3_K_M", "id_ok": false, ... "capabilities": ["tools", "thinking", "completion"], ...}
{"name": "bge-m3:latest", "id_ok": true, ... "capabilities": ["embedding"], "parameter_size": "566.70M"}
{"name": "qwen3:1.7b", "id_ok": true, ... "capabilities": ["completion", "tools", "thinking"], "parameter_size": "2.0B"}
{"name": "qwen3:4b", "id_ok": true, ... "capabilities": ["completion", "tools", "thinking"], "parameter_size": "4.0B"}
loaded_after: []
```

讀數：五個已安裝模型皆本機 GGUF；`bge-m3` 只有 `embedding`；`hf.co/...` 不符 N13；三支 API 皆不載入模型（`loaded_after: []`）。本機無遠端模型可實測，遠端分支以單元測試假回應覆蓋（沿用 `services/gateway/tests/test_ollama_local_boundary.py:42`「`data["remote_host"] = "https://ollama.com"`」的假造法）。

## D1 端點形狀

`GET /v1/local-models` → 200 `{"models": [{"id": "qwen3:4b", "parameter_size": "4.0B"}, …]}`，依 `id` 排序，`Cache-Control: no-store`；403 同源防線；503 `LOCAL_MODELS_UNAVAILABLE` 只在三種情形：`/api/status` 或 `/api/tags` 失敗或形狀不符、雲端功能未停用、整體逾時（見 D4）；單一模型的 `/api/show` 失敗只剔除該項（D2）。503 本體只含 `code`，例外不寫日誌、不回顯 Ollama 回應。
連線一律沿用 `app.state.ollama.client`（`OllamaClient` 已驗證只連迴環位址、`trust_env=False`、不追蹤轉址），不另開 httpx 客戶端。`parameter_size` 取 `/api/show` 的 `details.parameter_size`，非字串或超過 16 字元時回 `null`，只供顯示。清單上限 64 項，超出取排序前 64。
證偽：`uv run pytest services/gateway/tests/test_local_models.py` 斷言回應通過 `contracts/openapi.yaml` 的 `LocalModels` schema 驗證、503 本體只含 `code`。

## D2 篩選規則（四條全過才入清單）

1. `/api/status` 的 `cloud.disabled is True`；否則整份 503，不回部分清單。理由：與 `_call` 一致，雲端未停用時任何本機模型都可能被代理。
2. `/api/show` 通過本機判斷式：`remote_host`、`remote_model` 皆空，`details.format == "gguf"`，`model_info` 為非空物件。此式自 `ollama_client._call` 抽成 `ollama_client.is_local_model(metadata)`，`_call` 改呼叫它，行為不變。
3. `capabilities` 為串列且含 `"completion"`。
4. 名稱符合 `^[A-Za-z0-9._:-]{1,128}$`（契約 N13）。

判斷順序：先 1，再對 `/api/tags` 每項先判 4（不合者不呼叫 `/api/show`），再呼叫 `/api/show` 判 2、3。

單一模型的 `/api/show` 失敗只剔除該項；`/api/status` 或 `/api/tags` 失敗整份 503。
證偽：測試以假 transport 餵含 `remote_host`、`embedding`-only、帶斜線、`format: safetensors` 各一的清單，斷言四者皆不出現；`cloud.disabled: false` 時斷言 503 且未呼叫 `/api/tags`。

## D3 清單不是放行依據（屬取捨）

送出時的把關仍是 `_call` 的逐則檢查；清單只決定介面上的選項。取捨理由：若以清單當放行依據，清單與送出之間 Ollama 狀態可變（使用者 `ollama pull` 遠端別名、開啟雲端），逐則檢查才能擋住這段時間差；保留兩道而不是改成一道。代價是同一判斷式每次送出與列清單各跑一次，皆為本機請求。
證偽：既有 `test_ollama_local_boundary.py` 的遠端模型零出境測試不改仍綠；本卡新增端到端負例：`target` 為 ollama＋清單外遠端 ID、假 Ollama transport 的 `/api/show` 帶 `remote_host` ⇒ 斷言 transport 收到的 `/api/chat` 為 0 次、回應 `route == "BLOCK"`、`reason_code == "LOCAL_UNAVAILABLE"`（`egress.py:115`「if target.provider == "ollama" or result.level == "HIGH_RISK":」之後 `except Exception:` 分支）。**不以雲端轉接器次數判**：ollama 目標一律進本機分支（`egress.py:89`「if target.provider == "ollama":」），轉接器次數恆為 0，刪掉本機檢查也照綠。附變異實錄：`is_local_model` 改恆真時此測試必須轉紅。

## D4 不載入模型、不佔顯卡

只呼叫 `/api/status`、`/api/tags`、`/api/show`；不呼叫 `/api/generate`、`/api/chat`。每次請求逾時 5 秒，`/api/show` 依序呼叫（避免同時對 Ollama 發大量請求）；整個端點另設 15 秒總逾時，逾時回 503，不回部分清單。最壞耗時因此為 15 秒，而非 64×5 秒。負責人 2026-12-11 指示顯卡工作一次一件，列清單不得觸發載入。
證偽：探針 `loaded_after: []`；單元測試斷言假 transport 未收到 `/api/generate`、`/api/chat`、`/api/pull`。

## D5 介面

- 兩頁 ollama 分支的 `<input pattern=…>` 改 `<select>`；標籤文字不變（「模型 ID」「會話模型 ID」），選項文字「`qwen3:4b`（4.0B）」。
- 進入 ollama 分支時載入清單；「重新載入本機模型」鈕重抓。
- 目前值（跟隨分類模型或會話保存的目標）不在清單：仍列為第一項，文字加「（不在本機清單）」，可繼續選用；送出時由 gateway 逐則檢查決定。
- 載入中：select 只含目前值，旁註「讀取本機模型中…」；清單載入不另外停用送出，`/v1/settings` 回應前的送出停用照 workspace-sidebars 規定（`openspec/changes/workspace-sidebars/specs/web-console/spec.md:69`「設定回應前，本地送出與新增會話 MUST 停用」）不變。
- 讀取失敗：select 只含目前值，下方 `role="alert"`「無法讀取本機模型清單」＋重新載入鈕；不退回文字框。
- 介面不做任何篩選或判定（web 元件規範「介面不含任何判定邏輯」）：只呈現 gateway 回傳的 `id`／`parameter_size`。
證偽：`App.test.tsx`、`Conversations.test.tsx` 斷言兩頁無 `pattern="[A-Za-z0-9._:\-]{1,128}"` 輸入框、有 select 且選項等於假端點回傳；`git grep -n -e 11434 -e api/tags -- apps/web/src ':!*.test.*'` 零命中（排除測試檔，測試本身須寫出這兩個字面量）。

## D6 錯誤碼

`ErrorBody.code` 加 `LOCAL_MODELS_UNAVAILABLE`（只用於本端點）。不沿用 `NOT_READY`：它是 `/readyz` 的分類模型預熱語意（`services/gateway/src/hybrid_gateway/app.py:201`），也列在 `ConversationTurn.error_code`；沿用會讓「清單讀不到」與「判定器未預熱」混成同一碼。屬取捨，理由同上。

## 未決呈裁

- 契約差異批准（`contract-delta.md`）｜阻塞實作｜呈負責人。

## v0.2 返修對照

| 來源 | 發現 | 藥方落點 |
|---|---|---|
| 紅隊 M／架構 M（同一條） | 「清單外遠端 ID ⇒ 雲端轉接器 0 次」恆真，假綠 | D3 證偽欄、proposal 決策 3、`specs/local-model-catalog/spec.md` 情境三、tasks 1.2、M-196 改為「假 Ollama `/api/chat` 0 次＋`route` BLOCK」並附變異實錄 |
| 架構 m | D1「任一 API 失敗 503」與 D2「單一 show 失敗只剔除」矛盾 | D1 改列三種 503 情形 |
| 架構 m | D6 理由「整頁提示」在 web 無落點 | D6 改以 `/readyz` 預熱語意為理由 |
| 紅隊 m | web 不直連證偽 grep 會命中測試檔自己 | D5 證偽改 `git grep … ':!*.test.*'` |
| 紅隊外包檢查 | 未寫死沿用哪個 HTTP 客戶端；N13 判斷順序 | D1 寫死沿用 `app.state.ollama.client`；D2 寫死判斷順序 |
| 架構 followup | 最壞耗時、載入中狀態未寫 | D4 加 15 秒總逾時；D5 加載入中狀態 |
| 架構回驗 M | v0.2 新句「載入中可送出」與 workspace-sidebars「設定回應前送出停用」互斥（淨回歸） | D5 載入中條、`specs/web-console/spec.md` 改為「清單載入不另外停用；設定回應前停用照舊」 |
| 架構回驗 m | contract-delta 503 描述未跟 D1 | `contract-delta.md` 第 2 條 503 改與 D1 三情形同字 |
