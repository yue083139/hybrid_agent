import importlib.util
import json
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().parents[2] / "probes" / "conversation_store_probe.py"
SPEC = importlib.util.spec_from_file_location("conversation_store_probe", PATH)
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


def test_probe_failure_returns_nonzero_and_still_cleans(monkeypatch, tmp_path):
    cleaned = []
    monkeypatch.setattr(probe.Resources, "cleanup", lambda self: cleaned.append(True))

    def failed(*args):
        raise RuntimeError("合成磁碟故障")

    monkeypatch.setattr(probe, "redis_probe", failed)
    output = tmp_path / "result.json"
    assert probe.main(["--output", str(output)]) == 1
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["passed"] is False and result["cleanup"] == "passed"
    assert result["failure_type"] == "RuntimeError"
    assert "合成磁碟故障" not in output.read_text(encoding="utf-8")
    assert cleaned == [True]


def test_cleanup_failure_never_reports_success(monkeypatch, tmp_path):
    monkeypatch.setattr(probe, "redis_probe", lambda *args: {"engine": "redis"})
    monkeypatch.setattr(probe, "sqlite_probe", lambda *args: {"engine": "sqlite"})

    def failed(self):
        raise RuntimeError("合成清理故障")

    monkeypatch.setattr(probe.Resources, "cleanup", failed)
    output = tmp_path / "result.json"
    assert probe.main(["--output", str(output)]) == 1
    assert json.loads(output.read_text(encoding="utf-8"))["passed"] is False


def test_cleanup_refuses_foreign_container_before_docker(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("不得觸碰其他容器")

    monkeypatch.setattr(probe, "docker", forbidden)
    with pytest.raises(RuntimeError, match="PROBE_ASSERTION_FAILED"):
        probe.Resources().remove_container("unrelated-container")


def test_cleanup_refuses_wrong_label_without_removing(monkeypatch):
    resources = probe.Resources()
    name = resources.prefix + "-synthetic"
    resources.containers.append(name)
    seen = []

    class Result:
        stdout = "{}"

    def docker(*args, **kwargs):
        seen.append(args[0])
        return Result()

    monkeypatch.setattr(probe, "docker", docker)
    with pytest.raises(RuntimeError, match="PROBE_ASSERTION_FAILED"):
        resources.remove_container(name)
    assert seen == ["inspect"]
