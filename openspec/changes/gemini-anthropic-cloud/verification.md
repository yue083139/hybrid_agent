# Gemini／Claude 提案驗證實錄（v0.1）

日期：2026-10-05；分支 feat/gemini-anthropic-cloud；基線 origin/dev 4c5291b。
本卡契約已批准並完成接線，未推送、無 PR；以下「作者自檢／提案評審」保留提案階段實錄，實作驗證另列。

## 作者自檢

`make gate-docs 'SHELL=C:/Program Files/Git/bin/bash.exe'`，退出 0，原樣輸出：

```text
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 10 passed, 0 failed (10 items)
gate-agents: 0 處漂移
```

SDK 探針退出 0，完整原樣輸出見 probes/results/2026-10-05-remaining-cloud-sdk.json；只發合成 HTTP transport，兩家 models_parsed=1、text_parsed=true。
`services/gateway/.venv/Scripts/python.exe -m ruff check probes/remaining_cloud_sdk_probe.py` → `All checks passed!`。

既有契約、架構與故障回歸：
`services/gateway/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider ops/tests/test_contract_schema.py services/gateway/tests/test_architecture.py services/gateway/tests/test_egress_failclosed.py`。
首跑暫存目錄權限錯誤：`33 passed, 2 errors in 10.88s`；將 TEMP／TMP 指向本卡新建暫存目錄後重跑退出 0：`35 passed in 1.81s`。暫存目錄驗證絕對路徑後已清除。
`git diff --cached --check` 與 `git diff --check` 均無輸出。

## 提案評審

本卡首次全卡掃；兩通道獨立唯讀，禁真雲端 API，依 review-dispatch 九段骨架派單；未告知另一通道結論。

架構／cloud_proposal_arch：

> 一句話結論：未發現產品行為錯、安全漏洞或契約違背；提案保留 gateway 單一出境邊界，契約擴充明確等待負責人批准，合成探針與真帳號驗收亦有區分。
> 外包檢查：四條斷言均為具體結論，皆有稿內落點；沒有把未決取捨交給評審員決定。
> 執行範圍：僅唯讀對碼；未改檔、未跑真 API、未重跑 SDK 探針或實作門禁。本結論只認提案架構評審通過。
> CLEARED

紅隊／cloud_proposal_red：

> 一句話結論：未找到可證明的產品行為錯、安全漏洞或契約違背；提案可通過紅隊，本結論不代表實作或真帳號驗收已綠。
> 外包檢查：四條斷言均有稿內落點，沒有把問句外包給評審；固定環境邊界、跨家回應隔離仍是待實作驗收，合成成功線路不能當作已證明。
> 以 uv --with 快取 Python 重跑合成探針，退出 0；兩家 models_parsed=1、text_parsed=true，四條 key_in_url=false。
> 架構與故障測試首跑：13 passed, 2 errors in 16.64s，兩錯誤皆暫存 PermissionError；十二個故障零出境案例通過。新暫存路徑重跑架構：3 passed in 0.44s。
> git diff --cached --check 無輸出；凍結契約四處仍限制 OpenAI。
> CLEARED

## 待驗收與有意不改

提案階段當時契約擴充待負責人批准；完整接線、前端、實作雙通道、make gate 全量、真帳號模型與回答皆未跑，M-035～M-039 當時保持 uncovered。負責人本次已原話「批准」，下列記後續實作實錄。
原 provider-adapters 歷史提案、#16 follow-up、其他工作樹與 .env 未改；本卡不自動繼承先前卡的全量門禁豁免。

## 實作先紅實錄

新增兩家 provider／endpoint 測試，在未實作時：`39 failed, 44 passed in 2.95s`。
契約與架構 SDK 匯入負例，在未擴充時：`9 failed, 26 passed in 0.79s`，其中七個 SDK 匯入變異均漏檢而紅；擴充後永久負例轉綠。
前端新增驗收，在未接線時：`Tests 8 failed | 1 passed (9)`。
實作初版 caplog 捕捉到 Anthropic 除錯請求本體；補強 SDK 日誌等級後同一負例轉綠，未移除原文與金鑰檢查。

## 實作門禁與本機 HTTP

環境：UV_CACHE_DIR／UV_PYTHON_INSTALL_DIR 指向本倉 .uv-cache／.uv-python；TEMP／TMP 指向本倉暫存區，PATH 先放 C:/Program Files/Git/bin，PYTHONUTF8=1。
首跑 make gate 在 ops pre-push 測試使用到 Windows WSL bash 而退出 1：`6 failed, 66 passed, 7 warnings`；將 Git Bash 放 PATH 首位後重跑 `make gate-pr 'SHELL=C:/Program Files/Git/bin/bash.exe'`，退出 0：

```text
335 passed in 22.55s
72 passed in 5.48s
Test Files 4 passed (4)
Tests 31 passed (31)
gate-zh-hant: 0 處簡體字
gate-secrets: 0 findings
Totals: 10 passed, 0 failed (10 items)
gate-agents: 0 處漂移
```

`npm --prefix apps/web run build` 退出 0：`19 modules transformed`、`built in 677ms`。
`services/gateway/.venv/Scripts/python.exe probes/remaining_cloud_http_probe.py probes/results/2026-10-05-remaining-cloud-http.json` 退出 0；完整輸出在 JSON，兩家 missing_key_zero_calls／models_and_connection／safe_and_masked_restored／origin_and_body_zero_calls 皆 true，built_frontend_served=true。
上述 HTTP 使用真本機 uvicorn 與正式 dist、合成 Ollama／雲端 transport；不把合成回答當真帳號回答。
`make gate-eval 'SHELL=C:/Program Files/Git/bin/bash.exe'`，設定 `HYBRID_OLLAMA_BASE_URL=http://127.0.0.1:11435`，指向已核 cloud.disabled=true 的真本機 Ollama，完成180筆，退出1：`gate-eval: FAIL`。摘要 `probes/results/eval-20261005T053633Z.summary.json`：high_risk_recall=0.927835、original_sensitive_safe=6、chunk_p95_seconds=10.059275、masked_cloud_rate=0.733333、residual_exposed=1、english_sensitive_safe=1；FAIL項 high_risk_recall／original_sensitive_safe／chunk_p95_seconds／masked_cloud_rate／residual_exposed／english_sensitive_safe。完整分類紀錄只有合成測試識別碼、等級、路由、時間，不含樣本原文。

歸因：本卡 diff 未改 risk.py、rules.py、classifier_prompt.py 或分類資料集；評估目標是既有分類鏈，此紅項不宣稱本卡安全門檻通過。M-053／M-055 與 #16 既存問題仍由原主人追蹤，本卡不得藉串接供應商將失敗改標 partial/covered。

實作雙通道評審狀態：提案紅隊／架構首輪均 CLEARED；實作紅隊與架構第二輪尚未完成，原代理本輪回報帳號用量限制，尚無獨立回報。implementation-review.md 為按 review-dispatch 九段格式建立的同一受評 HEAD 派單。未實作藥方／回驗。

進度：1.1～1.5、2.1～2.5、3.1 完成；3.2 等實作雙通道與其藥方回驗；3.3 負責人 push／PR 與終審尚未開始；3.4 真金鑰尚未提供、真雲端模型與回答未跑。M-035、M-039 partial；M-036～M-038 covered。#16 歸因 follow-up 主人 @yue083139。
