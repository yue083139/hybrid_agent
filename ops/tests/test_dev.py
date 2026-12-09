"""開發啟動只沿用安全本機 Ollama；故障不得啟動 gateway。"""

import importlib.util
import json
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from hybrid_gateway.config import Settings

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("dev", ROOT / "ops/dev.py")
dev = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dev)


@pytest.fixture(autouse=True)
def isolated_device_fit(monkeypatch, tmp_path):
    # 裝置適配只用假顯卡與暫存快取；不讀真 nvidia-smi、不寫 .tmp/。
    monkeypatch.setattr(dev.device_fit, "read_gpu", lambda: ("Synthetic GPU", 8151))
    monkeypatch.setattr(dev.device_fit, "CACHE_PATH", tmp_path / "device-fit.json")
    monkeypatch.delenv("HYBRID_OLLAMA_CLASSIFIER_MODEL", raising=False)


def settings(url="http://127.0.0.1:11434", model="qwen3:4b"):
    return Settings(
        _env_file=None,
        ollama_base_url=url,
        ollama_classifier_model=model,
        gateway_port=8000,
        data_dir=Path("synthetic-missing-data"),
    )


def runtime(monkeypatch, *, missing=False, cloud=False, remote=False, done=True, pull_error=False):
    calls = []

    def response(request):
        calls.append(request)
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "synthetic"})
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": not cloud}})
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [] if missing else [{"name": "qwen3:4b"}]})
        if request.url.path == "/api/pull":
            data = {"error": "synthetic"} if pull_error else {"status": "success"}
            return httpx.Response(200, text=json.dumps(data) + "\n")
        if request.url.path == "/api/show":
            return httpx.Response(
                200,
                json={
                    "details": {"format": "gguf"},
                    "model_info": {"synthetic": True},
                    "remote_host": "synthetic" if remote else None,
                },
            )
        if request.url.path == "/api/generate":
            return httpx.Response(200, json={"done": done})
        if request.url.path == "/api/ps":
            size = 2500 * 1024 * 1024
            loaded = {"name": "qwen3:4b", "size": size, "size_vram": size}
            return httpx.Response(200, json={"models": [loaded]})
        if request.url.path == "/api/chat":
            verdict = {"level": "SAFE", "categories": [], "reason": ""}
            return httpx.Response(200, json={"message": {"content": json.dumps(verdict)}, "done": True})
        raise AssertionError(request.url.path)

    monkeypatch.setattr(dev, "verify_classifier", lambda config: True)
    client = httpx.Client(transport=httpx.MockTransport(response))
    return dev.Bootstrap(settings(), client=client), calls


def test_existing_service_preloads_without_spawn(monkeypatch):
    boot, calls = runtime(monkeypatch)
    monkeypatch.setattr(dev, "spawn_owned", lambda *a, **k: pytest.fail("不應重啟現有服務"))
    boot.prepare()
    generated = [json.loads(r.content) for r in calls if r.url.path == "/api/generate"]
    payload = [body for body in generated if body["keep_alive"] != 0][-1]
    assert payload == {
        "model": "qwen3:4b",
        "prompt": "",
        "stream": False,
        "keep_alive": "10m",
        "options": {"num_ctx": 8192},
    }
    assert "/api/pull" not in [r.url.path for r in calls]
    boot.close()


def test_missing_model_pulls_before_preload(monkeypatch):
    boot, calls = runtime(monkeypatch, missing=True)
    boot.prepare()
    paths = [r.url.path for r in calls]
    assert paths.index("/api/pull") < paths.index("/api/show") < paths.index("/api/generate")


@pytest.mark.parametrize(
    "options", [{"cloud": True}, {"remote": True}, {"done": False}, {"missing": True, "pull_error": True}]
)
def test_failure_never_reports_prepared(monkeypatch, options):
    boot, _ = runtime(monkeypatch, **options)
    with pytest.raises(dev.DevFailure):
        boot.prepare()


@pytest.mark.parametrize(
    "url",
    [
        "https://localhost:11434",
        "http://example.com",
        "http://user@localhost:11434",
        "http://localhost:11434/path",
    ],
)
def test_nonlocal_or_ambiguous_endpoint_refused(url):
    with pytest.raises(dev.DevFailure):
        dev.Bootstrap(settings(url=url))


def test_new_service_disables_cloud_and_is_owned(monkeypatch):
    boot, calls = runtime(monkeypatch)
    transport = boot.client._transport
    original = transport.handler
    first = True

    def response(request):
        nonlocal first
        if first:
            first = False
            raise httpx.ConnectError("synthetic", request=request)
        return original(request)

    transport.handler = response
    process = Mock()
    process.poll.return_value = None
    spawn = Mock(return_value=process)
    monkeypatch.setattr(dev, "spawn_owned", spawn)
    monkeypatch.setattr(dev, "ollama_executable", lambda: "synthetic-ollama")
    stop = Mock()
    monkeypatch.setattr(dev, "stop_owned_process", stop)
    boot.prepare()
    env = spawn.call_args.kwargs["env"]
    assert env["OLLAMA_NO_CLOUD"] == "1"
    assert env["OLLAMA_KV_CACHE_TYPE"] == "f16"
    assert env["OLLAMA_HOST"] == "127.0.0.1:11434"
    assert env["OLLAMA_CONTEXT_LENGTH"] == "8192"
    boot.close()
    stop.assert_called_once_with(process)


def test_classifier_warmup_failure_blocks_gateway(monkeypatch):
    boot, _ = runtime(monkeypatch)
    monkeypatch.setattr(dev, "verify_classifier", lambda config: False)
    with pytest.raises(dev.DevFailure):
        boot.prepare()


def test_main_failure_does_not_spawn_gateway(monkeypatch):
    fake = Mock()
    fake.prepare.side_effect = dev.DevFailure("合成故障")
    monkeypatch.setattr(dev, "Bootstrap", Mock(return_value=fake))
    spawn = Mock()
    monkeypatch.setattr(dev, "spawn_owned", spawn)
    monkeypatch.setattr(dev, "preflight", lambda: 0)
    monkeypatch.setattr(dev, "get_settings", settings)
    for name in ("check_ports", "build_web", "ensure_history"):
        monkeypatch.setattr(dev, name, Mock())
    assert dev.main() == 1
    fake.close.assert_called_once()
    spawn.assert_not_called()


def test_doctor_preflight_failure_stops_before_build_or_services(monkeypatch):
    monkeypatch.setattr(dev, "preflight", lambda: 1)
    spawn = Mock()
    monkeypatch.setattr(dev, "spawn_owned", spawn)
    for name in ("get_settings", "check_ports", "build_web", "ensure_history", "Bootstrap"):
        monkeypatch.setattr(dev, name, Mock(side_effect=AssertionError(f"unexpected {name}")))
    assert dev.main() == 1
    spawn.assert_not_called()


def test_owned_server_read_timeout_retries_until_ready(monkeypatch):
    boot, _ = runtime(monkeypatch)
    original = boot.client._transport.handler
    pending = 2

    def response(request):
        nonlocal pending
        if request.url.path == "/api/version" and pending:
            pending -= 1
            raise httpx.ReadTimeout("synthetic", request=request)
        return original(request)

    boot.client._transport.handler = response
    process = Mock()
    process.poll.return_value = None
    monkeypatch.setattr(dev, "spawn_owned", Mock(return_value=process))
    monkeypatch.setattr(dev, "ollama_executable", lambda: "synthetic-ollama")
    monkeypatch.setattr(dev.time, "sleep", lambda delay: None)
    monkeypatch.setattr(dev, "stop_owned_process", Mock())
    boot.start()
    assert pending == 0
    boot.close()


def test_gateway_uses_configured_port_and_preserves_exit_code(monkeypatch):
    fake = Mock()
    monkeypatch.setattr(dev, "Bootstrap", Mock(return_value=fake))
    config = settings().model_copy(update={"gateway_port": 18425, "allowed_origins": ""})
    fake.prepare.return_value = config
    monkeypatch.setattr(dev, "get_settings", lambda: config)
    gateway = Mock()
    gateway.wait.return_value = 7
    gateway.poll.return_value = 7
    spawn = Mock(return_value=gateway)
    monkeypatch.setattr(dev, "spawn_owned", spawn)
    monkeypatch.setattr(dev, "preflight", lambda: 0)
    for name in ("check_ports", "build_web", "ensure_history", "wait_http", "check_local_routes"):
        monkeypatch.setattr(dev, name, Mock())
    monkeypatch.setattr(dev, "frontend_command", lambda: ["synthetic-vite"])
    assert dev.main() == 7
    assert spawn.call_args_list[0].args[0][-1] == "18425"
    fake.close.assert_called_once()


def test_cleanup_targets_owned_process_tree(monkeypatch):
    process = Mock()
    process.poll.return_value = 0
    dev.stop_owned_process(process)
    process.close.assert_called_once()


def test_preview_cloud_block_uses_fixed_503():
    import ast
    import asyncio

    from hybrid_gateway import egress

    tree = ast.parse((ROOT / "probes/dev_startup_preview.py").read_text(encoding="utf-8"))
    hook = next(
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "HOOK" for t in node.targets)
    )
    function = next(
        node
        for node in ast.parse(hook).body
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "blocked_cloud"
    )
    namespace = {"egress": egress}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "<synthetic-hook>", "exec"), namespace)
    with pytest.raises(egress.DispatchFailure) as failure:
        asyncio.run(namespace["blocked_cloud"]())
    assert failure.value.code == "PROVIDER_UNAVAILABLE"
    assert failure.value.status == 503
