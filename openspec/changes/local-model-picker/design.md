# 設計：local-model-picker v0.1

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

`GET /v1/local-models` → 200 `{"models": [{"id": "qwen3:4b", "parameter_size": "4.0B"}, …]}`，依 `id` 排序，`Cache-Control: no-store`；403 同源防線；503 `LOCAL_MODELS_UNAVAILABLE`（Ollama 連不上、任一 API 失敗或回應形狀不符、雲端功能未停用）。`parameter_size` 取 `/api/show` 的 `details.parameter_size`，非字串或超過 16 字元時回 `null`，只供顯示。清單上限 64 項，超出取排序前 64。
證偽：`uv run pytest services/gateway/tests/test_local_models.py` 斷言回應通過 `contracts/openapi.yaml` 的 `LocalModels` schema 驗證、503 本體只含 `code`。

## D2 篩選規則（四條全過才入清單）

1. `/api/status` 的 `cloud.disabled is True`；否則整份 503，不回部分清單。理由：與 `_call` 一致，雲端未停用時任何本機模型都可能被代理。
2. `/api/show` 通過本機判斷式：`remote_host`、`remote_model` 皆空，`details.format == "gguf"`，`model_info` 為非空物件。此式自 `ollama_client._call` 抽成 `ollama_client.is_local_model(metadata)`，`_call` 改呼叫它，行為不變。
3. `capabilities` 為串列且含 `"completion"`。
4. 名稱符合 `^[A-Za-z0-9._:-]{1,128}$`（契約 N13）。

單一模型的 `/api/show` 失敗只剔除該項；`/api/status` 或 `/api/tags` 失敗整份 503。
證偽：測試以假 transport 餵含 `remote_host`、`embedding`-only、帶斜線、`format: safetensors` 各一的清單，斷言四者皆不出現；`cloud.disabled: false` 時斷言 503 且未呼叫 `/api/tags`。

## D3 清單不是放行依據（屬取捨）

送出時的把關仍是 `_call` 的逐則檢查；清單只決定介面上的選項。取捨理由：若以清單當放行依據，清單與送出之間 Ollama 狀態可變（使用者 `ollama pull` 遠端別名、開啟雲端），逐則檢查才能擋住這段時間差；保留兩道而不是改成一道。代價是同一判斷式每次送出與列清單各跑一次，皆為本機請求。
證偽：既有 `test_ollama_local_boundary.py` 的遠端模型零出境測試不改仍綠；本卡新增「`target.model` 為清單外遠端 ID ⇒ 雲端轉接器呼叫 0 次」負例。

## D4 不載入模型、不佔顯卡

只呼叫 `/api/status`、`/api/tags`、`/api/show`；不呼叫 `/api/generate`、`/api/chat`。每次請求逾時 5 秒，`/api/show` 依序呼叫（避免同時對 Ollama 發大量請求）。負責人 2026-12-11 指示顯卡工作一次一件，列清單不得觸發載入。
證偽：探針 `loaded_after: []`；單元測試斷言假 transport 未收到 `/api/generate`、`/api/chat`、`/api/pull`。

## D5 介面

- 兩頁 ollama 分支的 `<input pattern=…>` 改 `<select>`；標籤文字不變（「模型 ID」「會話模型 ID」），選項文字「`qwen3:4b`（4.0B）」。
- 進入 ollama 分支時載入清單；「重新載入本機模型」鈕重抓。
- 目前值（跟隨分類模型或會話保存的目標）不在清單：仍列為第一項，文字加「（不在本機清單）」，可繼續選用；送出時由 gateway 逐則檢查決定。
- 讀取失敗：select 只含目前值，下方 `role="alert"`「無法讀取本機模型清單」＋重新載入鈕；不退回文字框。
- 介面不做任何篩選或判定（web 元件規範「介面不含任何判定邏輯」）：只呈現 gateway 回傳的 `id`／`parameter_size`。
證偽：`App.test.tsx`、`Conversations.test.tsx` 斷言兩頁無 `pattern="[A-Za-z0-9._:\-]{1,128}"` 輸入框、有 select 且選項等於假端點回傳；`grep -rn "11434\|api/tags" apps/web/src` 零命中。

## D6 錯誤碼

`ErrorBody.code` 加 `LOCAL_MODELS_UNAVAILABLE`（只用於本端點）。不沿用 `NOT_READY`：後者語意是 gateway 未就緒，介面對它的處理（整頁提示）與「清單讀不到」不同。屬取捨，理由同上。

## 未決呈裁

- 契約差異批准（`contract-delta.md`）｜阻塞實作｜呈負責人。
