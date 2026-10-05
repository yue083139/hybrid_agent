"""真本機 HTTP 與正式前端建置探針；雲端及分類回應全為合成 transport。"""

import json
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx
import httpx2
import uvicorn
from cryptography.fernet import Fernet
from hybrid_gateway import providers
from hybrid_gateway.app import create_app
from hybrid_gateway.config import Settings
from hybrid_gateway.vault import Vault

KEY = "0" * 32


def probe():
    wires = []

    def upstream(request):
        gemini = request.url.host == "generativelanguage.googleapis.com"
        response = httpx.Response if gemini else httpx2.Response
        wires.append({"method": request.method, "host": request.url.host, "path": request.url.path})
        if request.method == "GET":
            body = (
                {"models": [{"name": "models/synthetic-model", "supportedGenerationMethods": ["generateContent"]}]}
                if gemini else {"data": [{"id": "synthetic-model", "display_name": "合成模型", "type": "model",
                                         "created_at": "2026-01-01T00:00:00Z"}], "has_more": False,
                               "first_id": "synthetic-model", "last_id": "synthetic-model"}
            )
        else:
            payload = json.loads(request.content)
            text = payload["contents"][0]["parts"][0]["text"] if gemini else payload["messages"][0]["content"]
            body = (
                {"candidates": [{"content": {"parts": [{"text": text}], "role": "model"}, "finishReason": "STOP"}]}
                if gemini else {"id": "msg_0", "type": "message", "role": "assistant", "model": "synthetic-model",
                               "content": [{"type": "text", "text": text}], "stop_reason": "end_turn",
                               "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}
            )
        return response(200, json=body)

    def local(request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={"details": {"format": "gguf"}, "model_info": {"architecture": "synthetic"}})
        payload = json.loads(request.content)
        verdict = {"injection": False, "evidence": ""} if "injection" in payload["format"]["properties"] else {"level": "SAFE", "categories": [], "reason": ""}
        return httpx.Response(200, json={"message": {"content": json.dumps(verdict)}, "done": True, "prompt_eval_count": 100})

    original_http = providers._http_client
    original_gemini = providers._gemini_http_client
    providers._http_client = lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(upstream), trust_env=False, follow_redirects=False)
    providers._gemini_http_client = lambda: httpx.AsyncClient(transport=httpx.MockTransport(upstream), trust_env=False, follow_redirects=False)
    checks = {}
    try:
        with tempfile.TemporaryDirectory() as temp, socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
            vault = Vault(Path(temp) / "synthetic.db", Fernet.generate_key())
            app = create_app(settings=Settings(_env_file=None, gateway_port=port, high_risk_action="BLOCK"),
                             vault=vault, ollama_transport=httpx.MockTransport(local))
            server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", access_log=False, log_config=None))
            worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
            worker.start()
            try:
                deadline = time.monotonic() + 10
                while not server.started and worker.is_alive() and time.monotonic() < deadline:
                    time.sleep(0.01)
                assert server.started
                with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:
                    assert client.get("/").status_code == 200
                    checks["built_frontend_served"] = True
                    for provider in ("gemini", "anthropic"):
                        before = len(wires)
                        missing = client.get(f"/v1/providers/{provider}/models")
                        assert missing.status_code == 409 and len(wires) == before
                        assert client.put(f"/v1/keys/{provider}", json={"api_key": KEY}).status_code == 200
                        models = client.get(f"/v1/providers/{provider}/models")
                        assert models.status_code == 200 and models.json()["models"] == [{"id": "synthetic-model"}]
                        assert models.headers["cache-control"] == "no-store"
                        assert client.post(f"/v1/providers/{provider}/test").json() == {"provider": provider, "connected": True}
                        for message, route in (("說明彩虹", "CLOUD"), ("通知demo@example.test", "CLOUD_MASKED")):
                            result = client.post("/v1/chat", json={"message": message, "target": {"provider": provider, "model": "synthetic-model"}})
                            assert result.status_code == 200 and result.json()["route"] == route
                            assert result.json()["answer"] == message
                        before = len(wires)
                        assert client.get(f"/v1/providers/{provider}/models", headers={"Origin": "https://invalid.example.test"}).status_code == 403
                        assert client.post(f"/v1/providers/{provider}/test", json={"message": "合成原文"}).status_code == 422
                        assert len(wires) == before
                        checks[provider] = {"missing_key_zero_calls": True, "models_and_connection": True,
                                            "safe_and_masked_restored": True, "origin_and_body_zero_calls": True}
            finally:
                server.should_exit = True
                worker.join(timeout=10)
                assert not worker.is_alive()
    finally:
        providers._http_client = original_http
        providers._gemini_http_client = original_gemini
    return {"checks": checks, "wires": wires, "success_source": "local_http_with_synthetic_upstreams", "live_cloud_answer": "未跑"}


if __name__ == "__main__":
    output = json.dumps(probe(), ensure_ascii=False, indent=2)
    Path(sys.argv[1]).write_text(output + "\n", encoding="utf-8")
    print(output)
