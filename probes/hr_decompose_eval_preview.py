"""探針：把凍結的人事事件拆解候選接進出貨判定鏈，跑完整 180 筆預覽（classifier-hr-event-rule）。

上游沿用 candidate_eval_preview 的 V5 凍結候選（須帶 --no-reason，與三次 4B 量測同條件）；
本探針只再替換 risk.semantic_signals＝出貨語意規則 ∪ 拆解訊號。拆解輸出無法解析或逾時即拋例外，
由出貨鏈判 CLASSIFIER_UNAVAILABLE（fail-closed）。結果僅供提案預覽，不是 gate-eval 驗收；讀數出來後不得再調候選。
用法：PYTHONUTF8=1 uv run --project services/gateway python probes/hr_decompose_eval_preview.py \
  --no-reason --model qwen3:4b --base-url http://127.0.0.1:11435 --results <檔>
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import candidate_eval_preview  # noqa: E402,F401  — 匯入即完成 V5 候選的替換
import classifier_grounded_probe as cand  # noqa: E402
import gate_eval  # noqa: E402
import hr_event_decompose_probe as hr  # noqa: E402

from hybrid_gateway import risk  # noqa: E402

shipped_signals = risk.semantic_signals
STATS = {"calls": 0, "hits": 0}


def _category(item: dict) -> str:
    if item["attribute"] == "unannounced_business_plan" or item["subject"] == "specific_organization":
        return "COMPANY_CONFIDENTIAL"
    return "PII"


def semantic_signals(masked: str) -> list[str]:
    found = set(shipped_signals(masked))
    STATS["calls"] += 1
    fired, detail, fault = hr.judge(masked)
    if fault:
        raise RuntimeError("hr decompose invalid output")
    if cand.FAULTS["timeout"]:
        cand.FAULTS["timeout"] = 0
        raise TimeoutError("hr decompose timeout")
    if fired:
        STATS["hits"] += 1
        found |= {_category(it) for it in detail}
    return sorted(found)


def _setup():
    base = "http://127.0.0.1:11434"
    if "--base-url" in sys.argv:
        base = sys.argv[sys.argv.index("--base-url") + 1]
    model = sys.argv[sys.argv.index("--model") + 1] if "--model" in sys.argv else "qwen3:4b"
    cand.MODEL, cand.OLLAMA, cand.TIMEOUT = model, base.rstrip("/") + "/api/chat", 30
    risk.semantic_signals = semantic_signals


_setup()

if __name__ == "__main__":
    code = gate_eval.main()
    print(f"hr_decompose: {STATS}", file=sys.stderr)
    raise SystemExit(code)
