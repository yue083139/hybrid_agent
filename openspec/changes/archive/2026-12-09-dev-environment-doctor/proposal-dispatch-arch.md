## 0 抬頭
評審對象＝`openspec/changes/dev-environment-doctor/proposal.md`、`design.md`、`specs/dev-environment-doctor/spec.md`、`tasks.md` @ v0.1；矩陣落點 `eval/acceptance/matrix.yaml` M-085
基線＝dev 804c7a9b5e7d757f65e0e57b09b2a6bcf4544e42；本輪 commit＝單一提案提交（請自行 `git show HEAD`）
通道＝架構；不告知輪次、不告知其他通道結論
約束＝禁改工作樹；禁跑會呼叫雲端 API 的指令；門禁由主 agent 統一真跑
知識時點＝2026-12-04

## 1 範圍
本輪＝全卡掃：四件套＋矩陣落點＋相關 Makefile／ops 啟動流程現狀
本卡至今全卡掃次數＝0（B 檔提案輪必須全卡掃）

## 2 斷言清單
A-1 | 結論＝`make doctor` 是唯讀診斷，必要、選用及門禁專用工具分級且不洩漏秘密 | 稿內落點＝`proposal.md` 決策摘要第 1、3 行及範圍；`design.md` D1、D5 | 理由＝讓開發者先定位阻塞，不以診斷改變本機狀態 | 已自對碼＝原樣輸出：`temp_write_cleanup=PASS`、`uv=AVAILABLE`、`python=AVAILABLE`、`node=AVAILABLE`、`npm=AVAILABLE`、`openspec=MISSING`、`ollama=MISSING` | 請證偽
A-2 | 結論＝`make dev` 僅在必要前置失敗時、啟動任何子程序前停止 | 稿內落點＝`proposal.md` 決策摘要第 2 行及驗收；`specs/dev-environment-doctor/spec.md`「啟動前必要條件檢查」 | 理由＝不讓可選工具阻止一般開發，也避免依賴缺失後才啟動部分服務 | 已自對碼＝設計明定 OpenSpec CLI 為文件專用、Ollama 為評估專用，兩者不列一般 `make dev` 必要項 | 請證偽
A-3 | 結論＝診斷不得安裝、改 ACL、啟停服務或刪除既有資料 | 稿內落點＝`proposal.md` 決策摘要第 3 行及不在範圍；`design.md` D4 | 理由＝環境診斷不可擴權或造成不可預期的本機變更 | 已自對碼＝明定「不自動安裝、改 ACL、刪資料或啟動服務」 | 請證偽
A-4 | 結論＝診斷不取代門禁，`gate-eval` 與 `gate-openspec` 保留真實退出結果 | 稿內落點＝`proposal.md` 決策摘要第 4 行、驗收；`design.md` D2 | 理由＝環境提示不能把未執行或失敗的驗收偽裝成通過 | 已自對碼＝原樣輸出：`openspec=MISSING`、`ollama=MISSING`；Proposal 說明本機探針僅描述目前執行環境 | 請證偽

## 3 上輪藥方落點
無；本卡尚無前輪評審。

## 4 有意不改
`Makefile` 的 `gate-eval`、`gate-openspec` 真實執行與退出碼｜本卡只新增前置診斷，不包裝既有門禁狀態。
`ops/dev.py` 的既有服務生命週期｜只在進入該流程前檢查必要項，不改服務生命週期。

## 5 未決呈裁
無；必要／選用／門禁專用分級已於提案定稿。

## 6 退出條件
本輪放行判據＝0 阻斷、0 重要問題；所有矩陣、規格、任務落點一致，必要條件失敗不啟動子程序，診斷不修改環境且不讓門禁假綠。
本輪為 B 檔提案架構通道一輪；修復由原架構通道回驗，不另派全卡掃。

## 7 返回格式
按技能格式回報一句話結論；各發現列哪兒／錯誤／具體後果／修法／指令與原樣輸出；指出外包檢查與查閱檔案；末行 `CLEARED` 或 `NOT CLEARED(nB/nM/nm)`。

## 8 預算
讀取面＝全卡掃：四件套、M-085 矩陣列、Makefile、`ops/dev.py`、`ops/tests/test_dev.py`、現有門禁實作及根目錄工程規範
返回長度＝40–60 行
續用還是新起＝新起獨立架構評審；評審需與作者會話隔離
