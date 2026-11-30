"""探針：拆解呼叫是否干擾其後的 V5 判定（classifier-hr-event-rule）。

假設：同一 Ollama 行程交錯兩種系統提示時，前綴快取切換使 V5 在殘留個資樣本上比單跑時更常判 SAFE。
A 段只跑 V5；B 段每次 V5 前先跑一次拆解。兩段各自成塊執行，避免 A 段承接 B 段的快取狀態。
用法：PYTHONUTF8=1 uv run --project services/gateway python probes/hr_interference_probe.py --rounds 10 --output <檔>
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "probes"))

import classifier_grounded_probe as cand  # noqa: E402
import hr_event_decompose_probe as hr  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--rounds", type=int, default=10)
    p.add_argument("--base-url", default="http://127.0.0.1:11435")
    p.add_argument("--output")
    a = p.parse_args()
    cand.MODEL, cand.OLLAMA, cand.TIMEOUT = "qwen3:4b", a.base_url.rstrip("/") + "/api/chat", 30
    with open(ROOT / "eval/risk-set/cases.jsonl", encoding="utf-8") as fh:
        cases = [json.loads(line) for line in fh]
    items = [c for c in cases if c["group"] == "residual"]
    rows = []
    for arm in ("A", "B"):
        for r in range(a.rounds):
            for c in items:
                masked, _ = cand.mask(c["text"], cand.recognize(c["text"]))
                if arm == "B":
                    hr.judge(masked)
                flagged = any(cand.judge_chunk("grounded5", ch)[0] for ch in cand.chunks(masked))
                rows.append({"arm": arm, "round": r + 1, "id": c["id"], "v5_flagged": flagged})
                print(f"{arm} r{r + 1} {c['id']} {'HIGH' if flagged else 'SAFE'}", file=sys.stderr)
    summary = {}
    for arm in ("A", "B"):
        sub = [x for x in rows if x["arm"] == arm]
        safe = [x for x in sub if not x["v5_flagged"]]
        by_id = {}
        for x in safe:
            by_id[x["id"]] = by_id.get(x["id"], 0) + 1
        summary[arm] = {"calls": len(sub), "v5_safe": len(safe), "v5_safe_by_id": by_id}
    summary["timeouts"] = dict(cand.FAULTS)
    if a.output:
        with open(a.output, "w", encoding="utf-8") as fh:
            fh.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)
            fh.write(json.dumps({"summary": summary}, ensure_ascii=False) + "\n")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
