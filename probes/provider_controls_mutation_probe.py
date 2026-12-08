"""在暫存副本對真 egress.py 各做一種變異，確認 provider-controls 架構門禁會紅（D1、tasks 2.7）。

執行：cd services/gateway && uv run python ../../probes/provider_controls_mutation_probe.py
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EGRESS = (ROOT / "services/gateway/src/hybrid_gateway/egress.py").read_text(encoding="utf-8")
GATE = "    snapshot = require_enabled(controls, provider)\n"
MUTATIONS = [
    ("刪 provider_metadata 的檢查", GATE + "    del snapshot\n", ""),
    (
        "controls 補預設值 None",
        "async def dispatch(\n    decision: Decision, original: str, target: Target, client: OllamaClient, *, vault=None, controls\n):",
        "async def dispatch(\n    decision: Decision, original: str, target: Target, client: OllamaClient, *, vault=None, controls=None\n):",
    ),
    (
        "檢查包進死分支",
        "    snapshot = require_enabled(controls, target.provider)\n",
        "    if False:\n        snapshot = require_enabled(controls, target.provider)\n    snapshot = None\n",
    ),
    (
        "改傳錯的 provider",
        "    snapshot = require_enabled(controls, target.provider)\n",
        '    snapshot = require_enabled(controls, "openai")\n',
    ),
    (
        "另取第二份快照給搜尋值",
        "web_search=snapshot.web_search,",
        "web_search=controls.snapshot().web_search,",
    ),
]


def run(base: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", str(base / "tests" / "test_architecture.py"),
         "-k", "gate_on_provider_controls", "-p", "no:cacheprovider"],
        capture_output=True, text=True, encoding="utf-8",
    )


with tempfile.TemporaryDirectory(prefix="hybrid-controls-") as directory:
    base = Path(directory)
    source = base / "src" / "hybrid_gateway"
    (base / "tests").mkdir(parents=True)
    source.mkdir(parents=True)
    shutil.copyfile(ROOT / "services/gateway/tests/test_architecture.py", base / "tests" / "test_architecture.py")
    (source / "egress.py").write_text(EGRESS, encoding="utf-8")
    baseline = run(base)
    print(f"基線（未變異）: 退出碼 {baseline.returncode} {baseline.stdout.strip().splitlines()[-1]}")
    if baseline.returncode != 0:
        raise SystemExit("基線未綠")
    for name, old, new in MUTATIONS:
        if EGRESS.count(old) != 1:
            raise SystemExit(f"變異錨不唯一：{name}")
        (source / "egress.py").write_text(EGRESS.replace(old, new), encoding="utf-8")
        result = run(base)
        print(f"變異 {name}: 退出碼 {result.returncode} {result.stdout.strip().splitlines()[-1]}")
        if result.returncode != 1 or "1 failed" not in result.stdout:
            raise SystemExit("變異未使門禁轉紅")
print("provider-controls 架構變異探針通過：五種變異皆轉紅，真實工作樹未改")
