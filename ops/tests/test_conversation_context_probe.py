"""逐則遮罩不能被 JSON 整體判定覆蓋；負例模擬投影失效。"""

import asyncio
import importlib.util
import json
from pathlib import Path

PATH = Path(__file__).resolve().parents[2] / "probes/conversation_context_probe.py"
SPEC = importlib.util.spec_from_file_location("conversation_context_probe", PATH)
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


def test_context_probe_preserves_individual_masks(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "probes/results").mkdir(parents=True)
    assert asyncio.run(probe.main()) == 0
    result = json.loads(
        (tmp_path / "probes/results/2026-10-10-conversation-context.json").read_text(encoding="utf-8")
    )
    assert result["checks"]["projected_ids_masked"]
    assert result["checks"]["risk_not_downgraded"]


def test_missing_masks_turn_probe_red(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "probes/results").mkdir(parents=True)
    monkeypatch.setattr(probe, "mask", lambda text, spans: (text, {}))
    assert asyncio.run(probe.main()) == 1
    result = json.loads(
        (tmp_path / "probes/results/2026-10-10-conversation-context.json").read_text(encoding="utf-8")
    )
    assert result["passed"] is False
    assert result["checks"]["projected_ids_masked"] is False
