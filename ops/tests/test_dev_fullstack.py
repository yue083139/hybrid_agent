"""全棧啟動失敗須清理自建程序，來源不得擴大到非本機。"""

import importlib.util
import os
import socket
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("fullstack_dev", ROOT / "ops/dev.py")
dev = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dev)


def config():
    return SimpleNamespace(
        gateway_port=18425, history_redis_port=16379, allowed_origins="", ollama_classifier_model="qwen3:4b"
    )


def test_build_failure_stops_before_gateway_and_closes_builder(monkeypatch):
    builder = Mock()
    builder.wait.return_value = 1
    monkeypatch.setattr(dev, "spawn_owned", Mock(return_value=builder))
    with pytest.raises(dev.DevFailure):
        dev.run_checked(["synthetic-build"], "合成建置失敗")
    builder.close.assert_called_once()


def test_build_timeout_closes_builder(monkeypatch):
    builder = Mock()
    builder.wait.side_effect = subprocess.TimeoutExpired("synthetic", 120)
    monkeypatch.setattr(dev, "spawn_owned", Mock(return_value=builder))
    with pytest.raises(dev.DevFailure):
        dev.run_checked(["synthetic-build"], "合成建置失敗")
    builder.close.assert_called_once()


def test_development_origins_preserve_existing_and_only_add_loopback():
    settings = config()
    settings.allowed_origins = "http://127.0.0.1:18400"
    env = dev.development_env(settings)
    assert set(env["HYBRID_ALLOWED_ORIGINS"].split(",")) == {
        "http://127.0.0.1:18400", "http://127.0.0.1:5173", "http://localhost:5173"
    }
    assert env["HYBRID_DEV_GATEWAY_PORT"] == "18425"
    assert env["HYBRID_GATEWAY_PORT"] == "18425"


def test_gateway_exit_cannot_leave_frontend_running():
    gateway, frontend = Mock(), Mock()
    gateway.poll.return_value = 7
    frontend.poll.return_value = None
    assert dev.supervise(gateway, frontend) == 7


def test_frontend_exit_cannot_report_success():
    gateway, frontend = Mock(), Mock()
    gateway.poll.return_value = None
    frontend.poll.return_value = 0
    assert dev.supervise(gateway, frontend) == 1


def test_storage_error_is_not_reported_ready():
    client = httpx.Client(
        base_url="http://127.0.0.1:5173",
        transport=httpx.MockTransport(lambda r: httpx.Response(
            503 if r.url.path == "/v1/keys" else 200, json={"code": "VAULT_UNAVAILABLE"}
        )),
    )
    with client, pytest.raises(dev.DevFailure, match="初始化"):
        dev.check_local_routes(client)


def test_foreign_origin_stays_rejected_by_gateway():
    from hybrid_gateway.api_guard import origin_allowed
    from hybrid_gateway.config import Settings

    settings = Settings(_env_file=None, allowed_origins="http://127.0.0.1:5173,http://localhost:5173")
    scope = {"client": ("127.0.0.1", 1), "headers": [(b"host", b"127.0.0.1:8000"), (b"origin", b"https://example.com")]}
    assert not origin_allowed(scope, settings)
    scope["headers"][-1] = (b"origin", b"http://127.0.0.1:5173")
    assert origin_allowed(scope, settings)


def test_main_cleans_gateway_if_frontend_spawn_fails(monkeypatch):
    boot, gateway = Mock(), Mock()
    boot.prepare.return_value = config()
    monkeypatch.setattr(dev, "get_settings", config)
    monkeypatch.setattr(dev, "Bootstrap", Mock(return_value=boot))
    for name in ("check_ports", "build_web", "ensure_history", "wait_http"):
        monkeypatch.setattr(dev, name, Mock(), raising=False)
    monkeypatch.setattr(dev, "frontend_command", Mock(return_value=["synthetic-vite"]), raising=False)
    monkeypatch.setattr(dev, "spawn_owned", Mock(side_effect=[gateway, OSError("synthetic")]))
    monkeypatch.setattr(dev, "preflight", lambda: 0)
    assert dev.main() == 1
    gateway.close.assert_called_once()
    boot.close.assert_called_once()


def test_nondefault_missing_redis_does_not_start_default_container(monkeypatch):
    settings = config()
    settings.history_redis_port = 18429
    monkeypatch.setattr(dev, "port_open", lambda port: False, raising=False)
    run = Mock()
    monkeypatch.setattr(dev, "run_checked", run, raising=False)
    with pytest.raises(dev.DevFailure):
        dev.ensure_history(settings)
    run.assert_not_called()


def test_occupied_port_is_not_reused_or_killed():
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        settings = config()
        settings.gateway_port = occupied.getsockname()[1]
        with pytest.raises(dev.DevFailure, match="占用"):
            dev.check_ports(settings)


def test_incompatible_existing_redis_is_not_replaced(monkeypatch):
    monkeypatch.setattr(dev, "port_open", lambda port: True, raising=False)
    monkeypatch.setattr(dev, "verify_history", lambda settings: False, raising=False)
    run = Mock()
    monkeypatch.setattr(dev, "run_checked", run, raising=False)
    with pytest.raises(dev.DevFailure):
        dev.ensure_history(config())
    run.assert_not_called()


@pytest.mark.parametrize("port", [0, 80, 5173, 65536])
def test_invalid_gateway_port_fails_before_spawning(port):
    settings = config()
    settings.gateway_port = port
    with pytest.raises(dev.DevFailure, match="gateway"):
        dev.check_ports(settings)


def test_main_build_failure_never_prepares_model_or_starts_servers(monkeypatch):
    monkeypatch.setattr(dev, "get_settings", config)
    monkeypatch.setattr(dev, "check_ports", Mock(), raising=False)
    monkeypatch.setattr(dev, "build_web", Mock(side_effect=dev.DevFailure("合成建置失敗")), raising=False)
    boot, spawn = Mock(), Mock()
    monkeypatch.setattr(dev, "Bootstrap", boot)
    monkeypatch.setattr(dev, "spawn_owned", spawn)
    assert dev.main() == 1
    boot.assert_not_called()
    spawn.assert_not_called()


def test_backend_change_closes_old_tree_before_new_server(monkeypatch):
    states = iter([{"synthetic.py": 1}, {"synthetic.py": 2}])
    monkeypatch.setattr(dev, "source_state", lambda: next(states))
    old, new = Mock(), Mock()
    old.poll.return_value = new.poll.return_value = None
    calls = []
    old.close.side_effect = lambda: calls.append("old_closed")

    def spawn(*args, **kwargs):
        calls.append("spawn")
        return old if len(calls) == 1 else new

    monkeypatch.setattr(dev, "spawn_owned", spawn)
    monkeypatch.setattr(dev, "wait_http", Mock())
    monkeypatch.setattr(dev, "check_local_routes", Mock())
    gateway = dev.GatewayReloader(config())
    assert gateway.poll() is None
    assert calls == ["spawn", "old_closed", "spawn"]
    gateway.close()
    new.close.assert_called_once()


def test_failed_reloaded_gateway_is_not_reported_ready(monkeypatch):
    states = iter([{"synthetic.py": 1}, {}])
    monkeypatch.setattr(dev, "source_state", lambda: next(states))
    old, new = Mock(), Mock()
    old.poll.return_value = None
    monkeypatch.setattr(dev, "spawn_owned", Mock(side_effect=[old, new]))
    monkeypatch.setattr(dev, "wait_http", Mock(side_effect=dev.DevFailure("合成重載失敗")))
    gateway = dev.GatewayReloader(config())
    with pytest.raises(dev.DevFailure):
        gateway.poll()
    gateway.close()
    old.close.assert_called_once()
    new.close.assert_called_once()


def test_same_second_same_size_edit_does_not_load_stale_bytecode(monkeypatch, tmp_path):
    module = tmp_path / "synthetic_cached.py"
    module.write_text("value = 'old'\n", encoding="utf-8")
    timestamp = 1700000000100000000
    os.utime(module, ns=(timestamp, timestamp))
    command = [sys.executable, "-c", "import synthetic_cached; print(synthetic_cached.value)"]
    assert subprocess.check_output(command, cwd=tmp_path, text=True).strip() == "old"
    module.write_text("value = 'new'\n", encoding="utf-8")
    os.utime(module, ns=(timestamp + 500000000, timestamp + 500000000))
    states = iter([{"synthetic.py": 1}, {"synthetic.py": 2}])
    monkeypatch.setattr(dev, "source_state", lambda: next(states))
    old, new = Mock(), Mock()
    old.poll.return_value = new.poll.return_value = None
    spawn = Mock(side_effect=[old, new])
    monkeypatch.setattr(dev, "spawn_owned", spawn)
    monkeypatch.setattr(dev, "wait_http", Mock())
    monkeypatch.setattr(dev, "check_local_routes", Mock())
    gateway = dev.GatewayReloader(config())
    gateway.poll()
    args = spawn.call_args.args[0]
    reader = args[:args.index("-m")] + command[1:]
    assert subprocess.check_output(reader, cwd=tmp_path, text=True).strip() == "new"
    gateway.close()
