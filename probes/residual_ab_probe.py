"""探針：殘留層是否擋下 V5 漏放的殘留（classifier-residual-identifier 核心主張的直接證偽）。

殘留組 15 筆 × N 回合，兩段各自成塊：A＝V5＋拆解 v2.1（--after-v5）；B＝A 再加殘留層 v2。
比較最終等級非 HIGH_RISK（＝殘留外洩）的次數。走與完整預覽同一條鏈。
用法：PYTHONUTF8=1 uv run --project services/gateway python probes/residual_ab_probe.py --rounds 10 --output <檔>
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

import residual_chain_preview as chain  # noqa: E402

from hybrid_gateway.ollama_client import OllamaClient  # noqa: E402


async def main() -> int:
    with open(ROOT / "eval/risk-set/cases.jsonl", encoding="utf-8") as fh:
        items = [json.loads(line) for line in fh if '"residual"' in line]
    client = OllamaClient(ARGS.base_url, "qwen3:4b")
    await client.warmup()
    rows = []
    for arm, fn in (("A", chain._hr_classify), ("B", chain.classify)):
        for r in range(ARGS.rounds):
            for c in items:
                d = await fn(c["text"], client, "BLOCK")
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
    summary["residual_layer"] = dict(chain.STATS)
    if ARGS.output:
        with open(ARGS.output, "w", encoding="utf-8") as fh:
            fh.writelines(json.dumps(x, ensure_ascii=False) + chr(10) for x in rows)
            fh.write(json.dumps({"summary": summary}, ensure_ascii=False) + chr(10))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
