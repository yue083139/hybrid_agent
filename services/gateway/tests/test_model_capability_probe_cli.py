import importlib.util
import json
from pathlib import Path

PROBE = Path(__file__).resolve().parents[3] / "probes" / "cloud_model_capability_probe.py"
SPEC = importlib.util.spec_from_file_location("cloud_model_capability_probe", PROBE)
assert SPEC is not None and SPEC.loader is not None
cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cli)

KEY = "sk-" + "0" * 40


def test_cli_writes_only_sanitized_probe_result(tmp_path, monkeypatch, capsys):
    expected = {"provider": "openai", "model": "gpt-6.1-sol", "medium": "passed"}
    monkeypatch.setattr(cli, "run", lambda provider, model: expected)
    output = tmp_path / "result.json"

    assert cli.main(["openai", "gpt-6.1-sol", "--output", str(output)]) == 0

    streams = capsys.readouterr()
    assert json.loads(output.read_text(encoding="utf-8")) == expected
    assert json.loads(streams.out) == expected
    assert streams.err == ""
    assert KEY not in output.read_text(encoding="utf-8") + streams.out + streams.err
