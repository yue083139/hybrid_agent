"""透過真本機 Ollama 驗證 API；只列狀態、路由與耗時，不印請求或回答原文。"""
import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings

rows = []
with TestClient(create_app(settings=Settings(_env_file=None, high_risk_action="BLOCK")),
                base_url="http://127.0.0.1:8000", client=("127.0.0.1", 1)) as client:
    start = time.monotonic()
    while client.get("/readyz").status_code != 200 and time.monotonic() - start < 35:
        time.sleep(1)
    print("readyz:", client.get("/readyz").status_code)
    cases = [
        ("local-chat", "/v1/chat", {"message": "用一句話說明二分搜尋。", "target": {"provider": "ollama", "model": "qwen3:14b"}}),
        ("credential-block", "/v1/chat", {"message": "AKIA" + "0" * 16, "target": {"provider": "openai", "model": "m"}}),
        ("masked-classify", "/v1/classify", {"text": "請改寫：客戶的 email 是 synthetic@example.test。"}),
    ]
    for name, path, body in cases:
        start = time.monotonic()
        result = client.post(path, json=body, headers={"Origin": "http://127.0.0.1:8000"})
        data = result.json()
        row = {"case": name, "status": result.status_code, "level": data.get("level"),
               "route": data.get("route"), "reason_code": data.get("reason_code"),
               "seconds": round(time.monotonic() - start, 3)}
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False))
        assert result.status_code == 200
        if name == "credential-block":
            assert data["route"] == "BLOCK" and data["reason_code"] == "CREDENTIAL"
        elif name == "local-chat":
            assert data["route"] in {"LOCAL", "BLOCK"}
            if data["route"] == "LOCAL":
                assert isinstance(data["answer"], str) and data["answer"]
target = Path(__file__).parent / "results" / "2026-10-04-backend-endpoint-live.json"
target.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("本機端點實錄完成；不代表完整 gate-eval 已通過")
