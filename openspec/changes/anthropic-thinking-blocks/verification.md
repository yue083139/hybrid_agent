# Claude 思考區塊相容修復驗證（v0.1）

日期：2026-10-05；分支 fix/anthropic-thinking-blocks；受評實作 89ebc9c。

## 重現與先紅

真線路經正式 create_app／分類／egress，Sonnet 5.5 回 end_turn、[thinking,text]，gateway 502；4.6 end_turn／[text]、gateway 200。僅 metadata 原樣輸出存 probes/results/2026-10-05-sonnet-thinking-before.json；原問句、回答、金鑰未入庫。
新增 `pytest -q services/gateway/tests/test_additional_cloud_provider.py -k anthropic_content` → `3 failed, 15 passed, 60 deselected in 6.64s`。
合成 `python probes/anthropic_thinking_probe.py` 原樣 → `{"outcome": "PROVIDER_ERROR", "thinking_excluded": null, "clients_closed": true}`。

## 修復後

`pytest -q services/gateway/tests/test_additional_cloud_provider.py` → `78 passed in 11.00s`。
合成探針原樣 → `{"outcome": "success", "thinking_excluded": true, "clients_closed": true}`。探針是診斷輸出，門禁以 pytest 斷言認綠。
同一真線路問題修復後 5.5 gateway 200、SAFE／CLOUD、answer_nonempty=true，仍為 [thinking,text]；4.6 200。原樣 metadata 存 probes/results/2026-10-05-sonnet-thinking-after.json。透過修復分支的 ASGI HTTP／真本機分類及真雲端回答，不宣稱 port 8000 dev 已更新。
`ruff check services/gateway probes/anthropic_thinking_probe.py` → `All checks passed!`。

## 評審

提案紅隊與架構各一輪，均 CLEARED；兩通道核對混合回應的既有實錄、白名單、拒絕與出境不變，未呼叫真 API。
實作紅隊回驗：`78 passed in 11.82s`，CLEARED；按型別擷取及非法區塊／截斷／金鑰回顯負例通過。
實作架構回驗：provider `78 passed`；架構／故障零出境 `46 passed`；合成探針 `success / thinking_excluded=true / clients_closed=true`，CLEARED。首次組合測試 `115 passed, 9 errors`，9 項均為預設暫存權限；新 workspace 暫存路徑重跑相關46項通過，不把錯誤當綠。
`make gate-pr 'SHELL=C:/Program Files/Git/bin/bash.exe'` 退出0：gateway `359 passed in 54.24s`、ops `72 passed in 6.18s`、web `4 files / 31 tests passed`；ruff／lint／typecheck 綠、繁中0處、secrets 0 findings、OpenSpec 11 passed/0 failed、agents0漂移。`npm --prefix apps/web run build` 退出0，19 modules transformed。
修復分支正式 uvicorn／HTTP 預覽 port8001，首頁200、readyz200；同一問題 Sonnet5.5 `status=200,level=SAFE,route=CLOUD,answer_nonempty=true`。port8000仍為合併後dev，不宣稱修復已上dev。
合併態全量 gate 未跑；既有分類評估紅項不因本次修復認綠。負責人推送、PR與終審待辦。

## 訂正落點與有意不改

`git grep -n 'part.type' -- :/` → providers.py:303／307／311 為 text／thinking／redacted_thinking 三分支。原全 text 實作改為 `_anthropic_text`。
gemini-anthropic-cloud design.md:24「Anthropic 僅接受 end_turn 且全為 text blocks」與該卡 spec.md:47「非文字或不完整回應拒絕」有意保留歷史，Claude 的例外由本卡新規格修訂。歸檔／同步時一併消除主規格歧義；follow-up 主人 @yue083139。
兩處 `.env`（倉根／services/gateway）Test-Path=False，未改；無 Codex 跨會話記憶檔。
dispatch、風險分類、規則、分類提示詞、契約與模型參數無 diff。#16 既有分類評估紅項主人 @yue083139，不認全量綠。

## 決策對照

D1 → providers.py `_anthropic_text`；D2 → 相同 helper 與既有 `_additional_chat` 非空／金鑰檢查、新增 anthropic_content 負例；D3 → dispatch 與請求參數無 diff。無實作偏離。
