"""以隔離合成程序驗證父退出與忽略終止訊號後仍清理子服務。"""

import importlib.util
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "process_group", root / "ops/process_group.py"
)
managed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(managed)


def listening(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.2):
            return True
    except OSError:
        return False


inner = (
    "import signal,socket,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); "
    's=socket.socket(); s.bind(("127.0.0.1",0)); s.listen(); '
    "print(s.getsockname()[1],flush=True); time.sleep(60)"
)
parent = (
    'import subprocess,sys; p=subprocess.Popen([sys.executable,"-B","-u","-c",'
    + repr(inner)
    + "],stdout=subprocess.PIPE,text=True); "
    "print(p.stdout.readline().strip(),flush=True)"
)
process = managed.spawn_owned(
    [sys.executable, "-B", "-u", "-c", parent], stdout=subprocess.PIPE, text=True
)
try:
    port = int(process.process.stdout.readline())
    parent_exit = process.wait(timeout=10)
    before = listening(port)
    process.close()
    for _ in range(50):
        if not listening(port):
            break
        time.sleep(0.1)
    after = listening(port)
    report = {
        "parent_exit": parent_exit,
        "child_alive_before_cleanup": before,
        "child_alive_after_cleanup": after,
        "marked_closed": process.closed,
    }
    print(json.dumps(report), flush=True)
    assert parent_exit == 0 and before and not after and process.closed
finally:
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.close()
