"""只更新後端檔案時間，驗證重載與本次合成會話保留。"""

import json
import os
import subprocess
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


def server_pid():
    script = (
        "Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue "
        "| Select-Object -First 1 -ExpandProperty OwningProcess; exit 0"
    )
    output = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command", script], text=True)
    return output.strip()


def main():
    with httpx.Client(base_url="http://127.0.0.1:5173", headers={"Origin": "http://127.0.0.1:5173"}, trust_env=False, timeout=10) as client:
        response = client.post("/v1/conversations", json={"target": {"provider": "ollama", "model": "qwen3:4b"}})
        response.raise_for_status()
        conversation = response.json()
        before = server_pid()
        try:
            os.utime(ROOT / "services/gateway/src/hybrid_gateway/app.py", None)
            deadline = time.monotonic() + 60
            changed = False
            while time.monotonic() < deadline:
                time.sleep(1)
                after = server_pid()
                if after and after != before:
                    try:
                        if client.get("/readyz").status_code == 200:
                            changed = True
                            break
                    except httpx.HTTPError:
                        pass
            read = client.get(f"/v1/conversations/{conversation['id']}")
            result = {"backend_worker_changed": changed, "ready_http": client.get("/readyz").status_code, "conversation_after_reload_http": read.status_code}
            read.raise_for_status()
        finally:
            deadline = time.monotonic() + 60
            while True:
                cleanup = client.delete(f"/v1/conversations/{conversation['id']}", params={"expected_revision": conversation["revision"]})
                if cleanup.status_code == 204:
                    break
                if time.monotonic() >= deadline:
                    cleanup.raise_for_status()
                time.sleep(1)
        result["cleanup_http"] = cleanup.status_code
        (ROOT / "probes/results/dev-fullstack-reload.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result), flush=True)
        if not changed:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
