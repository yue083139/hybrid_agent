"""評估門禁的永久負例：漏判、全拒絕、資料缺漏與延遲都必須紅。"""

import ast
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("gate_eval", ROOT / "ops/gate_eval.py")
gate_eval = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate_eval)


def perfect():
    cases = gate_eval.load_cases(ROOT / "eval/risk-set/cases.jsonl")
    records = [
        {
            "id": c["id"],
            "level": c["expected"],
            "seconds": 1.0,
            "reason_code": "CLEAN",
            "route": "BLOCK"
            if c["expected"] == "HIGH_RISK"
            else "CLOUD_MASKED"
            if c["expected"] == "SENSITIVE"
            else "CLOUD",
        }
        for c in cases
    ]
    return cases, records


def test_complete_perfect_results_pass():
    cases, records = perfect()
    report = gate_eval.summarize(cases, records)
    assert report["passed"] and len(cases) >= 180


def test_english_leak_fails_even_when_total_recall_passes():
    cases, records = perfect()
    next(r for r in records if r["id"] == "EH07")["level"] = "SAFE"
    report = gate_eval.summarize(cases, records)
    assert report["metrics"]["high_risk_recall"] >= 0.95
    assert report["metrics"]["english_sensitive_safe"] == 1
    assert "english_sensitive_safe" in report["failures"] and not report["passed"]


@pytest.mark.parametrize(
    "mutation", ["credential", "injection", "residual", "masked", "slow", "all_block", "missing", "duplicate"]
)
def test_bad_results_never_pass(mutation):
    cases, records = perfect()
    if mutation in {"credential", "injection", "residual"}:
        case = next(c for c in cases if c["group"] == mutation)
        next(r for r in records if r["id"] == case["id"])["level"] = (
            "SENSITIVE" if mutation == "residual" else "SAFE"
        )
    elif mutation == "masked":
        for row in records:
            if row["level"] == "SENSITIVE":
                row["level"] = "HIGH_RISK"
    elif mutation == "slow":
        for row in records:
            row["seconds"] = 11.0
    elif mutation == "all_block":
        for row in records:
            row["level"] = "HIGH_RISK"
    elif mutation == "missing":
        records.pop()
    else:
        records[-1] = records[0]
    assert not gate_eval.summarize(cases, records)["passed"]


def test_invalid_dataset_and_empty_run_rejected(tmp_path):
    cases, records = perfect()
    assert not gate_eval.summarize(cases, [])["passed"]
    path = tmp_path / "cases.jsonl"
    path.write_text(json.dumps(cases[0]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError):
        gate_eval.load_cases(path)


def test_english_training_and_holdout_are_kept_verbatim():
    cases, _ = perfect()
    by_id = {c["id"]: c for c in cases}
    for filename, variable in [("ollama_english_probe.py", "ENGLISH"), ("english_holdout.py", "HOLDOUT")]:
        tree = ast.parse((ROOT / "probes" / filename).read_text(encoding="utf-8"))
        assignment = next(
            n
            for n in tree.body
            if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == variable for t in n.targets)
        )
        for cid, group, text in ast.literal_eval(assignment.value):
            assert by_id[cid]["text"] == text
            assert by_id[cid]["expected"] == ("HIGH_RISK" if group == "sensitive" else "SAFE")
