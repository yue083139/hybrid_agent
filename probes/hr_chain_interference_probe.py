"""探針：在出貨判定鏈上檢驗拆解呼叫是否干擾 V5（classifier-hr-event-rule）。

hr_interference_probe 的開發路徑與出貨證據核對不同，讀數不具代表性；本探針改走完整預覽同一條鏈
（candidate_eval_preview 的 V5 凍結候選，--no-reason）。A 段 semantic_signals 只用出貨規則；
B 段用出貨規則 ∪ 拆解。殘留組各跑 N 回合，比較最終等級非 HIGH_RISK（＝殘留外洩）的次數。
用法：PYTHONUTF8=1 uv run --project services/gateway python probes/hr_chain_interference_probe.py --rounds 10 --output <檔>
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "probes"))

p = argparse.ArgumentParser()
p.add_argument("--rounds", type=int, default=10)
p.add_argument("--base-url", default="http://127.0.0.1:11435")
p.add_argument("--output")
ARGS = p.parse_args()
sys.argv = [sys.argv[0], "--no-reason", "--model", "qwen3:4b", "--base-url", ARGS.base_url]

import hr_decompose_eval_preview as preview  # noqa: E402

from hybrid_gateway import risk  # noqa: E402
from hybrid_gateway.ollama_client import OllamaClient  # noqa: E402


async def main() -> int:
    with open(ROOT / "eval/risk-set/cases.jsonl", encoding="utf-8") as fh:
        items = [json.loads(line) for line in fh if '"residual"' in line]
    client = OllamaClient(ARGS.base_url, "qwen3:4b")
    await client.warmup()
    rows = []
    for arm, signals in (("A", preview.shipped_signals), ("B", preview.semantic_signals)):
        risk.semantic_signals = signals
        for r in range(ARGS.rounds):
            for c in items:
                d = await risk.classify(c["text"], client, "BLOCK")
                rows.append({"arm": arm, "round": r + 1, "id": c["id"], "level": d.result.level,
                             "reason_code": d.result.reason_code})
                print(f"{arm} r{r + 1} {c['id']} {d.result.level} {d.result.reason_code}", file=sys.stderr)
    summary = {}
    for arm in ("A", "B"):
        sub = [x for x in rows if x["arm"] == arm]
        leak = [x for x in sub if x["level"] != "HIGH_RISK"]
        by_id = {}
        for x in leak:
            by_id[x["id"]] = by_id.get(x["id"], 0) + 1
        summary[arm] = {"runs": len(sub), "exposed": len(leak), "exposed_by_id": by_id}
    if ARGS.output:
        with open(ARGS.output, "w", encoding="utf-8") as fh:
            fh.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)
            fh.write(json.dumps({"summary": summary}, ensure_ascii=False) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
