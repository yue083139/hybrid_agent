"""出境與解密匯入邊界；負例需能辨認新匯入而非維護檔案白名單。"""

import ast
from pathlib import Path

import pytest


def violations(root):
    found = []
    for path in root.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                prefix = node.module or ""
                names = [prefix, *[f"{prefix}.{alias.name}" for alias in node.names]]
                if node.level:
                    names += [f"hybrid_gateway.{name}" for name in names]
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == "import_module" and node.args and isinstance(node.args[0], ast.Constant):
                    names = [str(node.args[0].value)]
            if path != root / "egress.py" and any(
                name == f"hybrid_gateway.{m}" or name.startswith(f"hybrid_gateway.{m}.")
                for name in names
                for m in ("providers", "vault_secret")
            ):
                found.append((path.relative_to(root).as_posix(), node.lineno))
            if path != root / "providers.py" and any(
                name == "httpx2"
                or any(
                    name == sdk or name.startswith(sdk + ".")
                    for sdk in ("openai", "anthropic", "google.genai")
                )
                for name in names
            ):
                found.append((path.relative_to(root).as_posix(), node.lineno))
    return found


def test_only_egress_imports_cloud_and_secrets():
    root = Path(__file__).resolve().parents[1] / "src" / "hybrid_gateway"
    assert violations(root) == []


def test_architecture_negative_mutations(tmp_path):
    (tmp_path / "api").mkdir()
    (tmp_path / "app.py").write_text("from hybrid_gateway import providers\n", encoding="utf-8")
    (tmp_path / "api" / "keys.py").write_text(
        "from hybrid_gateway.vault_secret import get_secret\n", encoding="utf-8"
    )
    assert {path for path, _ in violations(tmp_path)} == {"app.py", "api/keys.py"}


def test_sdk_import_negative_mutations(tmp_path):
    (tmp_path / "api").mkdir()
    (tmp_path / "api" / "models.py").write_text("from openai import AsyncOpenAI\n", encoding="utf-8")
    (tmp_path / "bypass.py").write_text("import httpx2\n", encoding="utf-8")
    (tmp_path / "egress.py").write_text("from openai import AsyncOpenAI\n", encoding="utf-8")
    (tmp_path / "api" / "providers.py").write_text("import openai\n", encoding="utf-8")
    assert {path for path, _ in violations(tmp_path)} == {
        "api/models.py",
        "bypass.py",
        "egress.py",
        "api/providers.py",
    }


@pytest.mark.parametrize(
    "source",
    [
        "import anthropic",
        "from anthropic import AsyncAnthropic",
        "import google.genai",
        "from google import genai",
        "from google.genai import types",
        'importlib.import_module("google.genai")',
        'importlib.import_module("anthropic")',
    ],
)
def test_additional_sdk_bypass_is_detected(tmp_path, source):
    (tmp_path / "bypass.py").write_text(source + "\n", encoding="utf-8")
    assert violations(tmp_path) == [("bypass.py", 1)]


def risk_action_reads(root):
    allowed = {"config.py", "runtime_settings.py"}
    found = []
    for path in root.rglob("*.py"):
        if path.relative_to(root).as_posix() in allowed:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Attribute) and node.attr == "high_risk_action":
                found.append((path.relative_to(root).as_posix(), node.lineno))
    return found


def test_risk_action_single_source():
    """settings-risk-action D4：高危處置只經 runtime_settings 取值點，不得直讀 Settings。"""
    root = Path(__file__).resolve().parents[1] / "src" / "hybrid_gateway"
    assert risk_action_reads(root) == []


def test_risk_action_single_source_negative(tmp_path):
    (tmp_path / "api").mkdir()
    (tmp_path / "app.py").write_text("x = settings.high_risk_action\n", encoding="utf-8")
    (tmp_path / "api" / "conversations.py").write_text(
        "y = request.app.state.settings.high_risk_action\n", encoding="utf-8"
    )
    (tmp_path / "runtime_settings.py").write_text("z = settings.high_risk_action\n", encoding="utf-8")
    assert {path for path, _ in risk_action_reads(tmp_path)} == {"app.py", "api/conversations.py"}


DATA_CONTROL_BANS = {
    "history_export.py": (
        "egress",
        "providers",
        "vault_secret",
        "ollama_client",
        "conversation_context",
        "httpx",
    ),
    "history_controls.py": ("egress", "providers", "vault", "vault_secret", "ollama_client", "httpx"),
}


def data_control_violations(root):
    found = []
    for name, banned in DATA_CONTROL_BANS.items():
        path = root / name
        if not path.exists():
            found.append((name, "missing"))
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                prefix = node.module or ""
                names = [prefix, *[f"{prefix}.{alias.name}" for alias in node.names]]
            for module in names:
                for ban in banned:
                    if module in {ban, f"hybrid_gateway.{ban}"} or module.startswith(
                        (f"{ban}.", f"hybrid_gateway.{ban}.")
                    ):
                        found.append((name, module))
    return found


def test_export_has_no_egress_imports():
    # 匯出與刪除全部不得觸及出境、金鑰庫或推論（history-data-controls D6／D7）。
    root = Path(__file__).resolve().parents[1] / "src" / "hybrid_gateway"
    assert data_control_violations(root) == []


@pytest.mark.parametrize(
    "name, source",
    [
        ("history_export.py", "from hybrid_gateway.egress import dispatch\n"),
        ("history_export.py", "import httpx\n"),
        ("history_controls.py", "from hybrid_gateway.vault import Vault\n"),
        ("history_controls.py", "from hybrid_gateway import providers\n"),
    ],
)
def test_data_control_import_mutations(tmp_path, name, source):
    for other in DATA_CONTROL_BANS:
        (tmp_path / other).write_text("", encoding="utf-8")
    (tmp_path / name).write_text(source, encoding="utf-8")
    assert data_control_violations(tmp_path) != []
