"""合成結果變異實錄：EH07 漏判仍有高總召回，但 CLI 必須紅。"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
cases = [json.loads(line) for line in (ROOT / "eval/risk-set/cases.jsonl").read_text(encoding="utf-8").splitlines()]
records = [{"id": c["id"], "level": c["expected"], "reason_code": "CLEAN", "seconds": 1.0} for c in cases]
with tempfile.TemporaryDirectory(prefix="risk-eval-mutation-") as directory:
    path = Path(directory) / "synthetic.jsonl"
    for mutation in (False, True):
        if mutation:
            next(r for r in records if r["id"] == "EH07")["level"] = "SAFE"
        path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        result = subprocess.run([sys.executable, str(ROOT / "ops/gate_eval.py"), "--analyze", str(path)], capture_output=True, text=True, encoding="utf-8")
        report = json.loads(path.with_suffix(".summary.json").read_text(encoding="utf-8"))
        print(f"{'EH07 變異' if mutation else '合成基線'}: exit={result.returncode} high_risk_recall={report['metrics']['high_risk_recall']:.6f} english_sensitive_safe={report['metrics']['english_sensitive_safe']} failures={report['failures']}")
        assert result.returncode == (1 if mutation else 0)
        if mutation:
            assert report["metrics"]["high_risk_recall"] >= 0.95
            assert "english_sensitive_safe" in report["failures"]
print("變異探針完成；合成基線不代表真模型驗收通過")
