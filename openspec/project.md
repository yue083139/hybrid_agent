# 專案脈絡 — hybrid_agent

本地／雲端混合 AI Agent 的中介層：使用者請求先在本機判定風險，安全的才送雲端大型語言模型，敏感的遮罩後送，高危的只在本機 Ollama 處理或拒絕。元件：gateway（Python 3.12 / FastAPI）、web（使用者介面，選型見 `web-console` 卡）、本地推論（Ollama）。

## 權威文件

- 介面：`contracts/`（凍結件，變更需負責人批准）
- 行為規格：`openspec/specs/`（按能力分目錄）
- 總體設計：`docs/main-proposal.md`；架構決策：`docs/decisions/`
- 工程規範：根 `CLAUDE.md`＋各元件 `CLAUDE.md`；先例正文 `docs/discipline-precedents.md`

## 卡的形態約定

- **必有** `proposal.md`：首屏決策摘要（3–5 行）＋矩陣落點＋目標／邊界（本卡不做）／驗收（可機械執行）／實錄結果（完成時追加真實指令與輸出）。
- **S 檔**四件套完整：proposal、design（每條決策帶證偽欄）、specs 增量、tasks。
- **B 檔**：proposal＋tasks 合計 ≤ 150 行，design 按需。
- **規格增量**：改系統行為的卡寫 `changes/<卡>/specs/` 增量，歸檔用 `openspec archive <卡名> --yes` 並入主規格；確實不改行為規格的卡在 `.openspec.yaml` 置 `skip_specs: true` 並在卡裡寫一句理由。
- 一個 change 對應一張卡、一個 PR；檔位寫進 PR 首屏第一行。
