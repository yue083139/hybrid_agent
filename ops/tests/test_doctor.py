"""工作流依賴診斷及啟動阻擋測試。"""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("doctor", ROOT / "ops/doctor.py")
doctor = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(doctor)


def test_profiles_keep_openspec_out_of_dev(monkeypatch, capsys):
    monkeypatch.setattr(
        doctor,
        "check_item",
        lambda name, profile, **kwargs: (name != "OpenSpec CLI", "缺少"),
    )
    assert doctor.main(["dev"]) == 0
    assert "OpenSpec CLI" not in capsys.readouterr().out
    assert doctor.main(["gate-pr"]) == 1
    assert "OpenSpec CLI" in capsys.readouterr().out


def test_output_does_not_echo_secrets_or_exception(monkeypatch, capsys):
    monkeypatch.setattr(doctor, "check_item", lambda *a, **k: (False, "修復提示"))
    doctor.main(["dev"])
    output = capsys.readouterr().out
    assert "sk-0000000000000000" not in output
    assert "synthetic exception" not in output
    assert "修復提示" in output


@pytest.mark.parametrize("profile", ["dev", "gate-eval"])
def test_unsafe_ollama_blocks_relevant_profile(monkeypatch, capsys, profile):
    monkeypatch.setattr(doctor, "ollama_status", lambda: "UNSAFE")
    assert doctor.main([profile]) == 1
    assert "雲端" in capsys.readouterr().out


def test_temp_probe_cleans_only_its_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(doctor.tempfile, "gettempdir", lambda: str(tmp_path))
    assert doctor.check_temp_directory()
    assert list(tmp_path.iterdir()) == []


def test_python_lookup_uses_and_removes_temporary_uv_cache(monkeypatch):
    captured = {}

    def run(command, **kwargs):
        captured.update(kwargs["env"])
        return type("Result", (), {"returncode": 0, "stdout": "synthetic-python"})()

    monkeypatch.setattr(doctor.shutil, "which", lambda name: "synthetic-uv")
    monkeypatch.setattr(doctor.subprocess, "run", run)
    assert doctor.python_312_available()
    assert captured["UV_CACHE_DIR"].startswith(doctor.tempfile.gettempdir())
    assert not Path(captured["UV_CACHE_DIR"]).exists()


def test_nonlocal_ollama_url_is_never_queried(monkeypatch):
    monkeypatch.setenv("HYBRID_OLLAMA_BASE_URL", "https://example.invalid")
    assert doctor.ollama_status() == "UNSAFE"


def test_invalid_redis_setting_returns_fixed_message(monkeypatch):
    secret = "sk-0000000000000000"
    monkeypatch.setenv("HYBRID_HISTORY_REDIS_PORT", secret)
    ok, message = doctor.check_item("Redis 或 Docker", "dev")
    assert not ok
    assert secret not in message


def test_redis_dependency_requires_redis_ping(monkeypatch):
    monkeypatch.setattr(doctor, "redis_ping", lambda port: (True, False))
    monkeypatch.setattr(doctor.shutil, "which", lambda name: "docker")
    monkeypatch.setattr(
        doctor.subprocess,
        "run",
        lambda *args, **kwargs: pytest.fail("不可用其他服務遮蔽佔用埠"),
    )
    ok, message = doctor.check_item("Redis 或 Docker", "dev")
    assert not ok
    assert "不是可用 Redis" in message


def test_make_dev_runs_doctor_before_any_child_process(monkeypatch):
    called = []
    monkeypatch.setattr(doctor, "main", lambda args: called.append(args) or 1)
    assert doctor.preflight() == 1
    assert called == [["dev"]]


def _fake_openspec(monkeypatch, version):
    import subprocess

    monkeypatch.setattr(doctor.shutil, "which", lambda name: "/bin/openspec" if name == "openspec" else None)
    monkeypatch.setattr(
        doctor.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a[0], 0, stdout=version + "\n", stderr=""),
    )


def test_openspec_version_must_match_ci_pin(monkeypatch):
    pinned = doctor.pinned_openspec()
    assert pinned and pinned.count(".") == 2
    _fake_openspec(monkeypatch, pinned)
    assert doctor.check_item("OpenSpec CLI", "gate-pr") == (True, "")
    _fake_openspec(monkeypatch, "2.4.0")
    ok, hint = doctor.check_item("OpenSpec CLI", "gate-pr")
    assert not ok
    assert "2.4.0" in hint and f"@fission-ai/openspec@{pinned}" in hint


def test_openspec_missing_hint_names_pinned_version(monkeypatch):
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    ok, hint = doctor.check_item("OpenSpec CLI", "gate-pr")
    assert not ok and f"@{doctor.pinned_openspec()}" in hint


def test_env_value_reads_root_dotenv_after_environment(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(
        "# HYBRID_HISTORY_REDIS_PORT=1\nHYBRID_HISTORY_REDIS_PORT=16380\nOTHER=x\n", encoding="utf-8"
    )
    monkeypatch.delenv("HYBRID_HISTORY_REDIS_PORT", raising=False)
    assert doctor.env_value("HYBRID_HISTORY_REDIS_PORT", "16379", tmp_path) == "16380"
    assert doctor.env_value("HYBRID_OLLAMA_BASE_URL", "預設", tmp_path) == "預設"
    monkeypatch.setenv("HYBRID_HISTORY_REDIS_PORT", "16381")
    assert doctor.env_value("HYBRID_HISTORY_REDIS_PORT", "16379", tmp_path) == "16381"
    assert doctor.env_value("HYBRID_HISTORY_REDIS_PORT", "16379", tmp_path / "missing") == "16381"


def test_env_value_matches_dotenv_comment_and_export(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text(
        "HYBRID_HISTORY_REDIS_PORT=16380 # 行尾註解\n"
        "export HYBRID_OLLAMA_BASE_URL=http://localhost:1\n"
        "HYBRID_GATEWAY_PORT=\"8001 #不是註解\"\n",
        encoding="utf-8",
    )
    for key in ("HYBRID_HISTORY_REDIS_PORT", "HYBRID_OLLAMA_BASE_URL", "HYBRID_GATEWAY_PORT"):
        monkeypatch.delenv(key, raising=False)
    assert doctor.env_value("HYBRID_HISTORY_REDIS_PORT", "16379", tmp_path) == "16380"
    assert doctor.env_value("HYBRID_OLLAMA_BASE_URL", "", tmp_path) == "http://localhost:1"
    assert doctor.env_value("HYBRID_GATEWAY_PORT", "", tmp_path) == "8001 #不是註解"
