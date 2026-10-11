## 0 抬頭
評審對象＝docs/cards/dev-ollama-startup.md 的原藥方與修正。
基線＝dev 3eaa062；本輪 commit＝d53ee54..eeecf65。
通道＝對抗；禁改真實工作樹、雲端 API、正式憑證及資料，只可隔離合成測試。
知識時點＝2026-10-11。

## 1 範圍
本輪＝原開方定點回驗：只核原漏清子服務藥方的 POSIX 補正及必要接線；Windows 與固定 503 已回驗通過，禁止新增全卡掃。
本卡至今全卡掃次數＝0；C 檔實作 diff 對抗已完成，只回驗原藥方，不擴大全卡。

## 2 斷言清單
A-1 | 結論＝父程序先退出仍清理本次子服務 | 稿內落點＝docs/cards/dev-ollama-startup.md「原對抗評審」、ops/process_group.py OwnedProcess.close、ops/dev.py stop_owned_process | 理由＝不能靠 parent.poll 冒認子服務退出 | 已自對碼＝19 passed in 9.51s，其中真 Windows 父退出碼 0、子埠仍監聽、close 後子埠關閉探針通過 | 請證偽
A-2 | 結論＝合成雲端拒絕固定 PROVIDER_UNAVAILABLE／503 | 稿內落點＝probes/dev_startup_preview.py HOOK、ops/tests/test_dev.py test_preview_cloud_block_uses_fixed_503、卡「原對抗評審」 | 理由＝不得用 TypeError 500 冒認固定拒絕 | 已自對碼＝19 passed in 9.51s；先紅 TypeError 缺 status，修正後永久探針通過 | 請證偽

## 3 上輪藥方落點
原報告 docs/reviews/dev-ollama-startup-red.review-red.md：NOT CLEARED(0B/1M/1m)；第一次回驗 NOT CLEARED(0B/1M/0m)，只剩 POSIX 忽略 SIGTERM 清理。
Job Object／程序群組容器 → d53ee54 ops/process_group.py、ops/dev.py、ops/tests/test_process_group.py。固定 status → 同 commit probes/dev_startup_preview.py、ops/tests/test_dev.py。
補正 eeecf65；自證定點 → 19 passed, 1 skipped in 5.84s；無網路 python:3.12 真 Linux 原碼探針先紅 child_alive_after_cleanup=true exit=1，修正後 false exit=0；父 exit=0，cleanup 前 child 活著、closed=true。原樣 stdout 已寫卡。
請獨立 git grep -n -e stop_owned_process -e spawn_owned -e DispatchFailure -- :/ 求差集；正式 .env 點名不改、不讀、不輸出；無倉外記憶檔。

## 4 有意不改
分類模型、提示詞、閾值、30 秒時限、憑證保管、contracts/ 及出境路由不改；沿用既有 Ollama 不關閉，已下載模型保留。

## 5 未決呈裁
無技術未決。合併候選 make gate 由作者真跑，評審不得啟停正在運行的驗收服務。負責人已確認 server page 通過並授權開 PR 合入。

## 6 退出條件
原兩項修正閉環且無使原修復失效、淨回歸或假綠掩蓋原病即放行；不新增全卡掃描。

## 7 返回格式
一句話結論；發現五行哪兒／什麼錯／具體後果／怎麼修／指令與輸出；附外包檢查、查閱檔案與未實跑限制。末行 CLEARED 或 NOT CLEARED(nB/nM/nm)。

## 8 預算
讀取面＝git diff d53ee54 eeecf65、原藥方、訂正字面量全集及必要接線；禁止啟停真 Ollama、下載模型或碰正式資料。
返回長度＝20 行上限；CLI 隔離會話續原通道定點回驗。
