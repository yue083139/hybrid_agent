"""跨資料根的程序鎖探針；只用合成檔案，不讀寫 OS 憑證。"""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path


def acquire(stream):
    stream.seek(0)
    if sys.platform == "win32":
        import msvcrt

        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split-lock", action="store_true")
    parser.add_argument("--child", choices=["hold", "try"])
    parser.add_argument("--lock-file", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.child:
        with args.lock_file.open("r+b") as stream:
            try:
                acquire(stream)
            except OSError:
                print("BUSY", flush=True)
                return 2
            print("ACQUIRED", flush=True)
            if args.child == "hold":
                sys.stdin.readline()
        return 0
    report = {"synthetic_only": True, "checks": {}}
    with tempfile.TemporaryDirectory(prefix="key-lock-probe-") as temp:
        root = Path(temp)
        (root / "a").mkdir()
        (root / "b").mkdir()
        lock = root / "profile-lifecycle.lock"
        lock.write_bytes(b"0")
        common = [
            sys.executable,
            "-B",
            str(Path(__file__).resolve()),
            "--lock-file",
            str(lock),
        ]
        holder = subprocess.Popen(
            [*common, "--child", "hold"],
            cwd=root / "a",
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            assert holder.stdout.readline().strip() == "ACQUIRED"
            competing = common
            if args.split_lock:
                other = root / "b" / "profile-lifecycle.lock"
                other.write_bytes(b"0")
                competing = [
                    sys.executable,
                    "-B",
                    str(Path(__file__).resolve()),
                    "--lock-file",
                    str(other),
                ]
            busy = subprocess.run(
                [*competing, "--child", "try"],
                cwd=root / "b",
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            report["checks"]["other_data_root_cannot_initialize_concurrently"] = (
                busy.returncode == 2 and busy.stdout.strip() == "BUSY"
            )
            holder.kill()
            holder.wait(timeout=10)
            retry = subprocess.run(
                [*common, "--child", "try"],
                cwd=root / "b",
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            report["checks"]["kill_releases_lock"] = (
                retry.returncode == 0 and retry.stdout.strip() == "ACQUIRED"
            )
        finally:
            if holder.poll() is None:
                holder.kill()
                holder.wait(timeout=10)
            holder.stdin.close()
            holder.stdout.close()
    report["passed"] = all(report["checks"].values())
    report["cleanup"] = "passed"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
