"""真 HTTP 金鑰端點實錄；主密鑰與 API 金鑰皆合成且只在暫存目錄。"""

import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

root = Path(__file__).resolve().parents[1]
rows = []
with tempfile.TemporaryDirectory(prefix="hybrid-vault-probe-") as directory:
    env = os.environ.copy()
    env.update(
        {
            "HYBRID_MASTER_KEY": base64.urlsafe_b64encode(b"0" * 32).decode(),
            "HYBRID_VAULT_PATH": str(Path(directory) / "vault.db"),
            "HYBRID_GATEWAY_PORT": "18001",
            "PYTHONPATH": str(root / "services/gateway/src"),
        }
    )
    for iteration in range(2):
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "hybrid_gateway.app:app",
                "--host",
                "127.0.0.1",
                "--port",
                "18001",
            ],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            with httpx.Client(
                base_url="http://127.0.0.1:18001",
                trust_env=False,
                headers={"Origin": "http://127.0.0.1:18001"},
            ) as client:
                deadline = time.monotonic() + 15
                while True:
                    try:
                        assert client.get("/healthz").status_code == 200
                        break
                    except httpx.ConnectError:
                        if time.monotonic() >= deadline:
                            raise
                        time.sleep(0.1)
                if iteration == 0:
                    result = client.put(
                        "/v1/keys/openai", json={"api_key": "sk-" + "0" * 24}
                    )
                    assert (
                        result.status_code == 200 and result.json()["last4"] == "0000"
                    )
                    rows.append(
                        {
                            "case": "same-origin-put",
                            "status": result.status_code,
                            "last4": "0000",
                        }
                    )
                statuses = client.get("/v1/keys")
                assert (
                    statuses.status_code == 200
                    and statuses.json()["keys"][0]["configured"]
                )
                assert "sk-" + "0" * 24 not in statuses.text
                rows.append(
                    {
                        "case": "restart-list" if iteration else "list",
                        "status": 200,
                        "configured": True,
                    }
                )
                if iteration:
                    foreign = client.put(
                        "/v1/keys/openai",
                        json={"api_key": "sk-" + "0" * 24},
                        headers={"Origin": "https://evil.example"},
                    )
                    assert foreign.status_code == 403
                    rows.append({"case": "foreign-origin", "status": 403})
                    deleted = client.delete("/v1/keys/openai")
                    assert deleted.status_code == 204 and deleted.content == b""
                    assert not client.get("/v1/keys").json()["keys"][0]["configured"]
                    rows.append({"case": "delete", "status": 204, "configured": False})
        finally:
            process.terminate()
            process.wait(timeout=15)

target = root / "probes/results/2026-10-04-vault-endpoint-live.json"
target.write_text(
    json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
print(json.dumps(rows, ensure_ascii=False))
