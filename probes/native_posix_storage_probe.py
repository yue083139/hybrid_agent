"""固定無網路 Linux 映像驗產品 POSIX 權限與鎖；不宣稱完整 gateway CI。"""

import argparse
import json
from pathlib import Path

from conversation_store_probe import PYTHON_IMAGE, Resources, docker

SETUP = """import json, multiprocessing, os, stat, sys, types
from pathlib import Path
package=types.ModuleType('hybrid_gateway'); package.__path__=[]; sys.modules['hybrid_gateway']=package
master=types.ModuleType('hybrid_gateway.master_key')
master.VaultUnavailable=type('VaultUnavailable',(Exception,),{})
sys.modules[master.__name__]=master
platform=types.ModuleType('platformdirs')
platform.user_data_path=lambda *a,**k: Path('/data/profile')
sys.modules['platformdirs']=platform
"""

BODY = """from hybrid_gateway.storage_paths import secure_directory
from hybrid_gateway.storage_lock import LifecycleLock
root=secure_directory(Path('/data/private'))
assert stat.S_IMODE(root.stat().st_mode)==0o700
wide=Path('/data/wide'); wide.mkdir(); wide.chmod(0o755)
try: secure_directory(wide)
except master.VaultUnavailable: pass
else: raise AssertionError('WIDE_ACCEPTED')
ready=multiprocessing.Event()
def hold():
 with LifecycleLock():
  ready.set()
  import time
  time.sleep(30)
p=multiprocessing.Process(target=hold); p.start(); assert ready.wait(10)
os.environ['HYBRID_DATA_DIR']='/data/other-root'
try: LifecycleLock().acquire()
except master.VaultUnavailable: pass
else: raise AssertionError('LOCK_NOT_SHARED')
p.kill(); p.join(10); assert not p.is_alive()
with LifecycleLock(): pass
assert stat.S_IMODE(Path('/data/profile/locks/key-lifecycle.lock').stat().st_mode)==0o600
print(json.dumps({'native_posix':True,'directory_0700':True,'wide_existing_refused':True,
'cross_root_exclusive':True,'kill_releases_lock':True,'lock_file_0600':True,
'dependency_scope':'platformdirs path and master exception stubbed; actual storage modules executed','passed':True}))
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    code = SETUP
    source = Path(__file__).resolve().parents[1] / "services/gateway/src/hybrid_gateway"
    for name in ("storage_paths", "storage_lock"):
        # 測本卡實際模組；隔離依賴只提供目錄來源與固定例外型別。
        code += "module=types.ModuleType(" + repr("hybrid_gateway." + name) + ")\n"
        code += (
            "sys.modules[module.__name__]=module; exec("
            + repr((source / (name + ".py")).read_text(encoding="utf-8"))
            + ",module.__dict__)\n"
        )
    code += BODY
    resources = Resources()
    try:
        name = resources.container(
            "posix", PYTHON_IMAGE, ["python", "-c", code], tmpfs=True
        )
        result = docker("start", "-a", name)
        report = json.loads(result.stdout)
        if not report.get("passed"):
            raise RuntimeError("POSIX_PROBE_FAILED")
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report))
    finally:
        resources.cleanup()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
