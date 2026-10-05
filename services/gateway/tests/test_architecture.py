"""出境與解密匯入邊界；負例需能辨認新匯入而非維護檔案白名單。"""

import ast
from pathlib import Path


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
                name == "openai" or name.startswith("openai.") or name == "httpx2" for name in names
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
