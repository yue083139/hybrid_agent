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


# storage-isolation D3：高危處置流入判定的唯一形狀是 risk_action.current()；
# 掃匯點參數而非掃讀法，getattr、model_dump、寫死值與改名別名一律在匯點現形。
ACTION_SINKS = {"classify": 2, "prepare_context": 3}
# 有意例外：指示判定只取等級不用路由，寫死最嚴的 BLOCK；prepare_context 把參數原樣轉交 classify。
ACTION_PASSTHROUGH = {("instructions.py", "const:BLOCK"), ("conversation_context.py", "param:action")}


def is_state(node):
    return (isinstance(node, ast.Name) and node.id == "state") or (
        isinstance(node, ast.Attribute) and node.attr == "state"
    )


def is_current_call(node):
    # 接收者限 state／*.state：任意物件長成 x.risk_action.current() 不算取值點（評審 m）。
    return (
        isinstance(node, ast.Call)
        and not node.args
        and not node.keywords
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "current"
        and isinstance(node.func.value, ast.Attribute)
        and node.func.value.attr == "risk_action"
        and is_state(node.func.value.value)
    )


def rebinds(function, name):
    for node in ast.walk(function):
        targets = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, (ast.AugAssign, ast.AnnAssign, ast.NamedExpr, ast.For, ast.AsyncFor)):
            targets = [node.target]
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            targets = [item.optional_vars for item in node.items if item.optional_vars]
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            if name in node.names:
                return True
        for target in targets:
            if any(isinstance(n, ast.Name) and n.id == name for n in ast.walk(target)):
                return True
    return False


def sink_name(func):
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def action_argument(call, index):
    for keyword in call.keywords:
        if keyword.arg == "action":
            return keyword.value
        if keyword.arg is None:
            return keyword.value
    if any(isinstance(arg, ast.Starred) for arg in call.args[: index + 1]):
        return call.args[0]
    return call.args[index] if len(call.args) > index else None


def parameters(function):
    args = function.args
    return {a.arg for a in (*args.posonlyargs, *args.args, *args.kwonlyargs)}


def classify_action_violations(root):
    found = []
    for path in root.rglob("*.py"):
        name = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        functions = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        top = {id(n) for n in tree.body}
        calls = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
        for node in ast.walk(tree):
            # 以字串取匯點（getattr(risk, "classify")、vars(risk)["classify"]）一律判紅。
            if isinstance(node, ast.Constant) and node.value in ACTION_SINKS:
                found.append((name, node.lineno, "string"))
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name in ACTION_SINKS and alias.asname not in (None, alias.name):
                        found.append((name, node.lineno, "alias"))
            elif isinstance(node, (ast.Name, ast.Attribute)) and sink_name(node) in ACTION_SINKS:
                if isinstance(node.ctx, ast.Load) and id(node) not in calls:
                    found.append((name, node.lineno, "reference"))
            if not isinstance(node, ast.Call) or sink_name(node.func) not in ACTION_SINKS:
                continue
            value = action_argument(node, ACTION_SINKS[sink_name(node.func)])
            if is_current_call(value):
                continue
            if isinstance(value, ast.Constant) and (name, f"const:{value.value}") in ACTION_PASSTHROUGH:
                continue
            if isinstance(value, ast.Name) and (name, f"param:{value.id}") in ACTION_PASSTHROUGH:
                owner = [
                    f
                    for f in functions
                    if f.lineno <= node.lineno <= f.end_lineno and value.id in parameters(f)
                ]
                inner = min(owner, key=lambda f: f.end_lineno - f.lineno) if owner else None
                # 轉交者須是模組頂層的匯點函式本身，且函式內不得重綁該參數（評審 m）。
                if (
                    inner is not None
                    and inner.name in ACTION_SINKS
                    and id(inner) in top
                    and not rebinds(inner, value.id)
                ):
                    continue
            found.append((name, node.lineno, "argument"))
    return found


def test_risk_action_reaches_classify_only_via_current():
    root = Path(__file__).resolve().parents[1] / "src" / "hybrid_gateway"
    assert classify_action_violations(root) == []


CURRENT = "state.risk_action.current()"


@pytest.mark.parametrize(
    "source",
    [
        "await classify(t, c, getattr(settings, 'high_risk_action'))\n",
        "await classify(t, c, settings.model_dump()['high_risk_action'])\n",
        "await classify(t, c, 'LOCAL')\n",
        "await classify(t, c, action='LOCAL')\n",
        "await classify(t, c, **{'action': 'LOCAL'})\n",
        "await classify(*args)\n",
        "await risk.classify(t, c, 'LOCAL')\n",
        "await classify(t, c, state.risk_action.current(value))\n",
        "await classify(t, c, state.other.current())\n",
        "await prepare_context(conv, m, c, 'LOCAL')\n",
        "from hybrid_gateway.risk import classify as judge\n",
        "pick = classify\n",
        "def f(action):\n    return classify(t, c, action)\n",
        "await getattr(risk, 'classify')(t, c, 'LOCAL')\n",
        "await vars(risk)['prepare_context'](v, m, c, 'LOCAL')\n",
        "await classify(t, c, SimpleNamespace(risk_action=fake).risk_action.current())\n",
        "await classify(t, c, fake.risk_action.current())\n",
    ],
)
def test_classify_action_guard_mutations(tmp_path, source):
    (tmp_path / "app.py").write_text(source, encoding="utf-8")
    assert classify_action_violations(tmp_path) != []


def test_classify_action_guard_allows_known_shapes(tmp_path):
    (tmp_path / "app.py").write_text(
        f"await classify(t, c, {CURRENT})\nawait prepare_context(v, m, c, action={CURRENT})\n",
        encoding="utf-8",
    )
    (tmp_path / "instructions.py").write_text("await classify(t, c, 'BLOCK')\n", encoding="utf-8")
    (tmp_path / "conversation_context.py").write_text(
        "async def prepare_context(v, m, c, action):\n    return await classify(t, c, action)\n",
        encoding="utf-8",
    )
    assert classify_action_violations(tmp_path) == []
    # 例外只綁檔名與形狀：同樣寫法換到別檔或換值即紅。
    (tmp_path / "other.py").write_text("await classify(t, c, 'BLOCK')\n", encoding="utf-8")
    (tmp_path / "instructions.py").write_text("await classify(t, c, 'LOCAL')\n", encoding="utf-8")
    assert {(p, k) for p, _, k in classify_action_violations(tmp_path)} == {
        ("other.py", "argument"),
        ("instructions.py", "argument"),
    }


@pytest.mark.parametrize(
    "body",
    [
        "    action = 'LOCAL'\n    return await classify(t, c, action)\n",
        "    action += ''\n    return await classify(t, c, action)\n",
        "    if (action := 'LOCAL'):\n        return await classify(t, c, action)\n",
        "    for action in ['LOCAL']:\n        return await classify(t, c, action)\n",
        "    async def prepare_context(action):\n        return await classify(t, c, action)\n",
    ],
)
def test_classify_action_passthrough_cannot_rebind(tmp_path, body):
    """例外檔內轉交者不得改寫參數，也不得以同名內層函式冒充（評審 m）。"""
    (tmp_path / "conversation_context.py").write_text(
        "async def prepare_context(v, m, c, action):\n" + body, encoding="utf-8"
    )
    assert classify_action_violations(tmp_path) != []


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


ADAPTERS = {"call_provider", "list_provider_models", "probe_provider_capabilities"}


def control_gate_violations(source: str):
    """provider-controls D1：呼叫轉接器的函式第一句須為
    snapshot = require_enabled(controls, <實際 provider>)。"""
    found = []
    for fn in ast.walk(ast.parse(source)):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        calls = [
            node
            for node in ast.walk(fn)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ADAPTERS
        ]
        if not calls:
            continue
        body = (
            fn.body[1:]
            if fn.body and isinstance(fn.body[0], ast.Expr) and isinstance(fn.body[0].value, ast.Constant)
            else fn.body
        )
        params = [a.arg for a in fn.args.args]
        expected = (
            "Name(id='provider', ctx=Load())"
            if "provider" in params
            else ("Attribute(value=Name(id='target', ctx=Load()), attr='provider', ctx=Load())")
        )
        first = body[0] if body else None
        gate = first.value if isinstance(first, ast.Assign) else None
        if not (
            isinstance(first, ast.Assign)
            and [ast.dump(t) for t in first.targets] == ["Name(id='snapshot', ctx=Store())"]
            and isinstance(gate, ast.Call)
            and isinstance(gate.func, ast.Name)
            and gate.func.id == "require_enabled"
            and len(gate.args) == 2
            and ast.dump(gate.args[0]) == "Name(id='controls', ctx=Load())"
            and ast.dump(gate.args[1]) == expected
        ):
            found.append((fn.name, "first-statement"))
        if any(ast.dump(call.args[0]) != expected for call in calls if call.args):
            found.append((fn.name, "adapter-provider"))
        kwonly = [a.arg for a in fn.args.kwonlyargs]
        defaults = dict(zip(kwonly, fn.args.kw_defaults, strict=True))
        if "controls" not in kwonly or defaults["controls"] is not None:
            found.append((fn.name, "controls-required"))
        if any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "snapshot"
            for node in ast.walk(fn)
        ):
            found.append((fn.name, "second-snapshot"))
    return found


def test_egress_entries_gate_on_provider_controls():
    source = (Path(__file__).resolve().parents[1] / "src" / "hybrid_gateway" / "egress.py").read_text(
        encoding="utf-8"
    )
    assert control_gate_violations(source) == []
    gated = {fn.name for fn in ast.walk(ast.parse(source)) if isinstance(fn, ast.AsyncFunctionDef)}
    assert {"dispatch", "provider_metadata", "probe_capabilities"} <= gated


GOOD_GATE = '''
async def provider_metadata(provider, *, vault=None, controls):
    """說明"""
    snapshot = require_enabled(controls, provider)
    return await list_provider_models(provider, secret)


async def dispatch(decision, original, target, client, *, vault=None, controls):
    snapshot = require_enabled(controls, target.provider)
    return await call_provider(target.provider, original, secret, web_search=snapshot.web_search)
'''


@pytest.mark.parametrize(
    "old, new, kind",
    [
        ("    snapshot = require_enabled(controls, provider)\n", "", "first-statement"),
        ('vault=None, controls):\n    """', 'vault=None, controls=None):\n    """', "controls-required"),
        (
            "    snapshot = require_enabled(controls, provider)\n",
            "    if False:\n        snapshot = require_enabled(controls, provider)\n",
            "first-statement",
        ),
        (
            "snapshot = require_enabled(controls, target.provider)",
            'snapshot = require_enabled(controls, "openai")',
            "first-statement",
        ),
        (
            "return await call_provider(target.provider,",
            'return await call_provider("openai",',
            "adapter-provider",
        ),
        (
            "    return await list_provider_models(provider, secret)",
            "    snapshot = controls.snapshot()\n    return await list_provider_models(provider, secret)",
            "second-snapshot",
        ),
    ],
)
def test_control_gate_mutations_turn_red(old, new, kind):
    assert control_gate_violations(GOOD_GATE) == []
    assert old in GOOD_GATE
    assert kind in {k for _, k in control_gate_violations(GOOD_GATE.replace(old, new))}


DEVICE_PROBES = ("nvidia-smi", "size_vram", "/api/ps")
ROUTING_FILES = ("risk.py", "egress.py", "app.py")


def device_probe_violations(root):
    """device-fit-classifier D5：量測與推薦只在 ops/；以量測特徵判，不以模組名判（D6 設定模組合法）。"""
    found = []
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        name = path.relative_to(root).as_posix()
        found += [(name, probe) for probe in DEVICE_PROBES if probe in text]
        if name in ROUTING_FILES and "device-fit.json" in text:
            found.append((name, "device-fit.json"))
    return found


def test_device_measurement_stays_in_ops():
    root = Path(__file__).resolve().parents[1] / "src" / "hybrid_gateway"
    assert device_probe_violations(root) == []


@pytest.mark.parametrize(
    "name, source",
    [
        ("probe.py", 'subprocess.run(["nvidia-smi"])\n'),
        ("api/fit.py", 'vram = item["size_vram"]\n'),
        ("ollama_client.py", 'await self.client.get("/api/ps")\n'),
        ("risk.py", 'ratio = read("settings/device-fit.json")\n'),
    ],
)
def test_device_measurement_mutations(tmp_path, name, source):
    (tmp_path / "api").mkdir()
    (tmp_path / name).write_text(source, encoding="utf-8")
    assert [path for path, _ in device_probe_violations(tmp_path)] == [name]
