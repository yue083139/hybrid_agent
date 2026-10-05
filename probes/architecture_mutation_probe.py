"""在暫存副本各插入一條越界匯入，確認真正的架構門禁會紅。"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="hybrid-architecture-") as directory:
    base = Path(directory)
    source = base / "src" / "hybrid_gateway"
    tests = base / "tests"
    (source / "api").mkdir(parents=True)
    tests.mkdir()
    shutil.copyfile(ROOT / "services/gateway/tests/test_architecture.py", tests / "test_architecture.py")
    for target, line in [("app.py", "from hybrid_gateway import providers\n"),
                         ("api/keys.py", "from hybrid_gateway.vault_secret import get_secret\n")]:
        path = source / target
        path.write_text(line, encoding="utf-8")
        result = subprocess.run([sys.executable, "-m", "pytest", "-q", str(tests / "test_architecture.py"),
                                 "-k", "only_egress", "-p", "no:cacheprovider"],
                                capture_output=True, text=True, encoding="utf-8")
        print(f"變異 {target}: 退出碼 {result.returncode}")
        print(result.stdout.strip().splitlines()[-1])
        if result.returncode != 1 or "1 failed" not in result.stdout:
            raise SystemExit("變異未使門禁轉紅")
        path.write_text("", encoding="utf-8")
print("架構變異探針通過：兩次錯時會紅，真實工作樹未改")
