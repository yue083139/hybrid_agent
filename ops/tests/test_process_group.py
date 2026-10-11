"""父程序退出後仍須關閉本次子服務，不能以父程序狀態冒認已清理。"""

import importlib.util
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("process_group", ROOT / "ops/process_group.py")
managed = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(managed)


def listening(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


@pytest.mark.parametrize(
    "ignore_term",
    [False, pytest.param(True, marks=pytest.mark.skipif(os.name == "nt", reason="POSIX 訊號探針"))],
)
def test_parent_exit_still_closes_child_service(ignore_term):
    inner = (
        'import socket,time; s=socket.socket(); s.bind(("127.0.0.1",0)); s.listen(); '
        "print(s.getsockname()[1],flush=True); time.sleep(60)"
    )
    if ignore_term:
        inner = "import signal; signal.signal(signal.SIGTERM,signal.SIG_IGN); " + inner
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
        assert process.wait(timeout=10) == 0
        assert listening(port)
        process.close()
        for _ in range(50):
            if not listening(port):
                break
            time.sleep(0.1)
        assert not listening(port)
        process.close()
    finally:
        process.close()


def test_owned_running_process_close_is_idempotent():
    process = managed.spawn_owned([sys.executable, "-B", "-c", "import time; time.sleep(60)"])
    process.close()
    assert process.poll() is not None
    process.close()
