## 1. 探針與凍結

- [x] 1.1 看候選結果前寫定短句事件調參組 E01–E10 與保留集 H01–H06（提交 edfb1cb，`probes/classifier_grounded_probe.py` sha256 `0a7c1926…1066c12`）。
- [x] 1.2 以凍結 V5 跑事件組 2 回合，重現漏判並保存原始輸出（`probes/results/2026-11-10-refreeze-v6-event-dev.jsonl`）。
- [x] 1.3 V7 提示跑完整調參集 2 回合：88／80，殘留與長文退步，不凍結；改採 V5＋reason 引文落地（candidate_r，凍結於 9ee6201）。
- [x] 1.4 凍結後保留集跑 1 次（2 回合 12／12，`probes/results/2026-11-10-refreeze-r-holdout.jsonl`），讀數入 design；不得據保留集再改候選。
- [x] 1.5 （2026-11-10 跑完 180/180：FAIL，四項紅，見 proposal 未決第 1 條；本卡依規停在提案）（負責人 2026-11-10「照你傾向的開後續卡」已含重跑預覽）以 candidate_r 接出貨鏈跑完整 180 筆預覽（隔離 Ollama `127.0.0.1:11435`、`OLLAMA_NO_CLOUD=1`）；FAIL 即停並呈裁。

## 2. 回寫上游卡

- [ ] 2.1 預覽 PASS 後回寫 `classifier-gate-convergence` 的 design D2（證據來源加 reason 引文）、proposal 未決第 2 條與 tasks 2.1，並把本卡 spec delta 併入上游（依提案品質准入「實作偏離提案的決策回提案改稿」）。
- [ ] 2.2 提案紅隊＋架構各一通道（兩卡合併送審，`Skill(review-dispatch)` 派單），藥方由原通道回驗。

## 3. 交付

- [ ] 3.1 本卡 PR 以 `feat/classifier-gate-convergence` 為基底；首屏寫檔位、評審閉環、預覽讀數；由負責人推送並終審。
