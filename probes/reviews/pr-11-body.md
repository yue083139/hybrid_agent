檔位：S（風險分級、遮罩與出境路徑）
評審閉環否：紅隊與架構實作評審及開方回驗 CLEARED；負責人終審待跑。
測試與門禁綠否：目前 make gate 綠；完整 gate-eval 與延遲門檻尚未完成，本 PR 保持草稿。

新增 /v1/classify、/v1/chat、/v1/settings 與 /readyz，按已批准契約回傳風險、片段與實際路由。規則先短路憑證與注入，再對遮罩後的每塊文字執行本地分類與注入偵測；任一步故障均高危、不走雲端轉接器。

需求證實：負責人指定第二階段前端後再要求「後端端點實作」。真本地探針顯示遮罩分類成功但耗時 27.578 秒，預熱及部分對話超過 30 秒；沒有調高逾時掩蓋效能問題。雲端轉接器另卡，本批沒有真雲端呼叫。

| 決策 | 落點 |
|---|---|
| 合併表、分塊、遮罩及還原 | risk.py、rules.py、test_merge_routing.py |
| 故障零出境 | test_egress_failclosed.py |
| 出境及解密唯一咽喉點 | egress.py、test_architecture.py、變異探針 |
| 全域來源限制與 422 不回顯 | api_guard.py、端點驗收 |
| Ollama 不得代理雲端 | ollama_client.py、test_ollama_local_boundary.py、design D13 |

驗證：make gate 退出碼 0，gateway 138 passed、ops 55 passed、第一階段前端 1 passed，繁中／secrets／OpenSpec／agents 全綠。Ollama 純本地永久負例修復前 7 failed，修復後通過；兩次架構變異各退出碼 1。實錄在 probes/results/2026-10-04-backend-endpoint-live.json。

Followup 主人 @yue083139：完整評估集與 gate-eval（M-014／M-015／M-052）未完成，效能門檻未過；架構測試的 egress 檔名豁免需收窄完整路徑。Ollama 必須設 OLLAMA_NO_CLOUD=1，當前原 daemon 未停用雲端，端點會安全拒絕。金鑰庫為後續 api-key-vault PR。

不都綠，紅在完整評估與延遲門檻、負責人終審未跑，歸因評估尚未落地與本機推論效能。

## 2026-10-05 安全驗收阻塞與主人

主人 @yue083139；後續模型選型 #14、繁中補強 #15。兩組4B候選的正式180筆均FAIL；#15新增英文EH07回歸，未採用。PR保持draft，不能以既有CI或評審綠認定安全門禁通過。

最新本地實錄：feat/classifier-zh-coverage HEAD 7d7ae79，gateway157／ops67／web1與gate-pr綠，gate-eval退出1；尚未推送，遠端PR內容並未包含這些提交。另備單向語意交叉驗證提案，新增SEMANTIC_RULE需負責人契約裁定，尚未改正式程式或契約。

使用者最終驗收：開啟網頁 → 填金鑰 → 問問題 → 看真實回答；雲端轉接仍待實作，不能以本地或假回應冒稱完成。


## 2026-10-05 接線裁定與整合現況

負責人裁定：「16門檻記為follow-up，優先接線前端，API契約審批通過，雲端先實作OPENAI」。舊文提及完整模型門檻阻塞接線的結論，依此新裁定更新；原FAIL數字及實錄完整保留，#16主人@yue083139，不認安全評估PASS。

OpenAI整合另卡#17，Gemini／Anthropic後續卡#18主人@yue083139。整合功能分支feat/openai-web-console已接既有前端、風險鏈與金鑰庫，PR門禁gateway220／ops67／前端21全通過、正式build成功；本機HTTP真Ollama SAFE/LOCAL回答200，分類4B為100% GPU。這些數字是整合功能分支的本地驗收，不代表本PR遠端HEAD或CI已同步。

本機網頁可開啟→設定OpenAI金鑰→測試連線→選模型→送訊息。真OpenAI模型清單與回答待使用者填真金鑰實測；未認綠。推送依規範由負責人執行，agent不git push。合併態全量門禁與負責人終審仍待完成。
