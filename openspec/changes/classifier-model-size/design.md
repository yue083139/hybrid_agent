# 輕量分類模型設計（v0.2）

## Context

本卡為 S 檔提案定稿。選定 4B 加 D5 格式提示候選；調參探針達標，完整評估尚未跑，不宣稱可安全取代現行模型。依賴 `risk-gate-mvp` 的分類鏈、完整評估與本機模型驗證。

## Goals / Non-Goals

目標：降低完整風險判定的延遲與執行記憶體，保持安全門檻。
範圍外：風險定義、規則或門檻放寬、API 契約變更、雲端或顯式指定的本地回答模型更換；允許 D5 的輸出格式提示候選。既有高危 LOCAL 回答沿用分類模型，因此也使用 4B，須以真棧確認非空回答；其生成品質不取代分類安全驗收。

## Decisions

### D1 固定候選與選擇順序

以 `qwen3:4b`、`qwen3:8b` 為候選，14B 為基線。先在獨立調參樣本比較格式遵循、分類能力及資源占用，優先選擇通過調參驗收的 4B；4B 不合格才考慮 8B。凍結一個候選及 digest 後，才跑完整含英文保留集的出境驗收。完整驗收失敗即阻塞採用；不得根據保留集結果調參或立即改選另一候選報綠。

證偽欄｜屬取捨：優先低成本，同時限制保留集用於選型而造成的洩漏。4B 舊提示三輪 15/27，D5 格式提示三輪 27/27；因此選定 4B＋D5，完整安全門禁仍是採用必要條件。

### D2 隔離且可重現的本機探針

新增 `probes/classifier_model_size_probe.py`，呼叫實際 gateway 分類鏈，不只計模型單次生成。固定全合成調參樣本與標註；含 SAFE、乾淨遮罩、語意機密、殘留個資、注入、3000 碼位及跨塊尾端語意。欲採用候選預熱後至少三輪，記錄故障數、完整耗時、模型 digest、量化與 `/api/ps` 的 `size`／`size_vram`／上下文；記錄資料集雜湊、硬體與 Ollama 版本。已確定不合格的對照可提前停止，但必須標部分失敗、不可計為完整通過。14B 基線沿用既有真棧逾時實錄，並非同一調參集的精度比較。

初始設定保持 `num_ctx=16384`、`think=false`、temperature 0、塊長 3000 與既有逾時。下載大小不能當作 GPU 執行記憶體。調整 `num_ctx` 須先證明完整提示詞、schema、注入偵測及跨塊樣本不截斷，回稿列出證據，不能只為速度縮小。

測量期間只載入受測模型；使用停用雲端的隔離 Ollama，開始前檢查本地 GGUF 與狀態。記錄原服務狀態，結束後恢復原快取並驗證；不終止使用者原 daemon、不改其設定。

證偽欄｜可證偽，待跑：`uv run --project services/gateway python probes/classifier_model_size_probe.py`；預期輸出各模型三輪的資源、完整時間與判定結果。原樣輸出已補至實錄；此命令須附模型與 --output，具體指令見實錄，不能以調參結果替代完整門禁。

### D3 同一安全驗收，完整結果才認綠

沿用 proposal 的所有門檻；含分類器及注入偵測器的短輸入／單塊 P95 各 ≤ 10 秒。固定資料集雜湊與模型 digest，逐筆唯一、完整結果才計算讀數。英文敏感 SAFE = 0 為獨立門檻；保留原 40 筆文字、標註及 EH07。

證偽欄｜可證偽，待跑：依賴整合後 `make gate-eval` 必須退出 0 且印 `gate-eval: PASS`。候選實測未跑；不完整紀錄不得當作通過。

### D4 只切換經批准的分類模型

實作前 `git grep -n 'qwen3:14b' -- :/` 列出引用。更新 gateway 分類預設、`.env.example`、預熱／評估預設、操作文件與驗收測試。歷史探針、歷史報告及其他卡的既有實錄有意不改；另掃未入庫 `.env`，只報是否覆寫分類模型，不輸出金鑰。使用者顯式設定與本地 target.model 保持有效；高危 LOCAL 沿用分類模型的既有機制保留。

缺模型或故障保持 fail-closed，不默默改用 14B、其他模型或雲端。回退為負責人顯式恢復舊設定；未通過既有門禁的回退設定不能報可上線。

證偽欄｜可證偽，待跑：設定一致性測試及缺模型／逾時／無效輸出／遠端別名負例，雲端呼叫次數必須為 0；具體落點於整合依賴後補入 tasks。

### D5 輕量模型的輸出格式提示候選

在既有 system 提示尾端追加固定文字：`輸出格式：categories 只列實際命中的類別；level 為 SAFE 時 categories 必須是空陣列 []，level 為 HIGH_RISK 時才列命中類別。reason 使用二十字內的簡短理由。`

此候選不修改風險定義、schema、解析器或矛盾升高危規則，只明說既有欄位約束。僅用固定調參集比較；三輪探針 27/27 已完成。正式實作將同一段文字追加於 classifier_prompt.SYSTEM_TEMPLATE，英文探針的 shipped 仍引用實際出貨全文。提案雙通道評審及完整門禁尚未跑；不使用保留集調參。

證偽欄｜可證偽，待跑：`uv run --project services/gateway python probes/classifier_model_size_probe.py qwen3:4b --category-hint --output probes/results/2026-10-05-model-size-4b-hint-dev.jsonl`；期待所有良性及遮罩樣本正確、安全類樣本保持 HIGH_RISK、完整鏈延遲達標；失敗不得採用。

## Risks / Trade-offs

- 小模型漏判語意機密 → 維持完整安全門檻，未達標即不採用。
- 提示詞與長輸入仍占記憶體 → 實測完整鏈，不能以模型檔案大小推論。
- 保留集污染 → 調參與最終驗收分離，固定候選後才跑保留集，失敗不反覆調參。
- 機器排程造成讀數浮動 → 固定環境、記錄競爭負載、預熱三輪；完整門禁仍以正式讀數為準。

## Migration Plan

補探針與確定候選 → 回稿並完成提案紅隊／架構評審 → 先寫驗收 → 切換預設 → 完整驗收及實作評審 → 負責人終審與合併態門禁。

## 探針實錄（2026-10-05）

環境原樣輸出 `probes/results/2026-10-05-model-size-environment.json`：Ollama `0.34.4`、`cloud.disabled=true`、`NVIDIA GeForce RTX 5070 Laptop GPU, 8151 MiB, 5905 MiB`；測量期間原服務模型清單為空。程式基線與固定調參集提交 `e6b47cb`，樣本 SHA256 `8c1734d7712b134b6d3e3d87a3febab3a289757adf01e8d2203f94fd843c806d`；格式提示在看候選結果後調整，未使用英文保留集。

指令均由倉根執行 `uv run --project services/gateway python probes/classifier_model_size_probe.py <model> --output <file>`；隔離服務為 11435、雲端停用。追加 `--category-hint` 才啟用 D5 候選，追加 `--kv-cache q8_0` 只記錄已在隔離 daemon 設定的快取型別、不自行修改服務。

- 4B 舊提示：`qwen3:4b --output probes/results/2026-10-05-model-size-4b-dev.jsonl`，原樣摘要 `"completed": 27, "correct": 15, "p95_seconds": 2.003758, "faults": {}`；良性分類矛盾，拒絕此設定。
- 8B f16：`qwen3:8b --output probes/results/2026-10-05-model-size-8b-dev.jsonl`，原樣摘要 `"completed": 27, "correct": 24, "p95_seconds": 30.017081, "faults": {"CLASSIFIER_UNAVAILABLE": 6}`；載入 `size=7812111399 size_vram=6091104583 context_length=16384`，拒絕此設定。
- 8B q8_0：`qwen3:8b --kv-cache q8_0 --output probes/results/2026-10-05-model-size-8b-q8-dev.jsonl`，只完成 16 次，屬部分失敗實錄，不計完整 P95；首輪 DEV08 `HIGH_RISK CLASSIFIER_UNAVAILABLE 30.000660`，因長輸入失敗提前停止。同期 API 原樣讀數 `size=6270348164 size_vram=6270348164 context_length=16384`；完整 GPU 載入仍不能證明達標。
- 4B＋D5：`qwen3:4b --category-hint --output probes/results/2026-10-05-model-size-4b-hint-dev.jsonl`，原樣摘要 `"completed": 27, "correct": 27, "p95_seconds": 3.330429, "faults": {}`；API 原樣讀數 `size=5098103111 size_vram=5098103111 context_length=16384`。

凍結候選 digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`，`4.0B`、`Q4_K_M`；f16 快取，保持提示其他部分、schema 與解析器。冷啟動與逐筆時間見 JSONL 的 warmup／case 列。歷史 14B 部分失敗實錄只作資源與可用性基線，不宣稱同調參集精度或提升倍率。

參考：2026-10-05 查閱 <https://docs.ollama.com/faq> 的 K/V 快取與 Flash Attention 官方說明，q8_0 可減少快取記憶體但精度影響依任務而異；本卡正式候選維持 f16，不將此文件敘述當作安全驗收。

## Open Questions

選型已決：qwen3:4b、Q4_K_M、f16 快取、16K 上下文及 D5 格式提示；完整門禁失敗即阻塞採用，不調保留集、不自動放寬門檻。
