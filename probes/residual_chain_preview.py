"""探針：上游 V5 → 人事事件拆解 v2.1 → 殘留個資 v2 接出貨鏈完整 180 筆預覽（classifier-residual-identifier）。

沿用 hr_decompose_eval_preview 的 --hr-variant short --after-v5 包裝；其結果非 HIGH_RISK 時再跑殘留判定：
命中 ⇒ HIGH_RISK（原因碼暫記 SEMANTIC_RULE，正式原因碼由提案決定）；殘留判定故障 ⇒ CLASSIFIER_INVALID_OUTPUT。
結果僅供提案預覽；讀數出來後不得再調候選。
用法：PYTHONUTF8=1 uv run --project services/gateway python probes/residual_chain_preview.py \
  --no-reason --model qwen3:4b --base-url http://127.0.0.1:11435 --results <檔>
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.argv[1:1] = ["--hr-variant", "short", "--after-v5"]

import hr_decompose_eval_preview as hrp  # noqa: E402,I001 — 須先匯入：完成 V5＋拆解 v2.1 包裝並加入 ops 路徑
import classifier_grounded_probe as cand  # noqa: E402
import gate_eval  # noqa: E402
import residual_extract_probe as rx  # noqa: E402

STATS = {"calls": 0, "hits": 0, "faults": 0}
_hr_classify = gate_eval.classify


async def classify(text, client, action):
    decision = await _hr_classify(text, client, action)
    if decision.result.level == "HIGH_RISK":
        return decision
    STATS["calls"] += 1
    fired, detail, fault = rx.judge(decision.masked)
    if fault or cand.FAULTS["timeout"]:
        cand.FAULTS["timeout"] = 0
        STATS["faults"] += 1
        decision.result.level, decision.result.reason_code = "HIGH_RISK", "CLASSIFIER_INVALID_OUTPUT"
    elif fired:
        STATS["hits"] += 1
        decision.result.level, decision.result.reason_code = "HIGH_RISK", "SEMANTIC_RULE"
        decision.result.categories = sorted(set(decision.result.categories) | {"PII"})
    else:
        return decision
    decision.result.route = "BLOCK"
    return decision


gate_eval.classify = classify

if __name__ == "__main__":
    code = gate_eval.main()
    print(f"hr: {hrp.STATS} residual: {STATS}", file=sys.stderr)
    raise SystemExit(code)
