"""顯式全棧驗收：僅送合成問題，不保存金鑰與回答原文。"""

import json
from pathlib import Path
from uuid import uuid4

import httpx

BASE = "http://127.0.0.1:5173"
RESULT = Path(__file__).with_name("results") / "dev-fullstack-runtime.json"


def summary(response):
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    return {
        "http": response.status_code,
        "code": payload.get("code"),
        "route": payload.get("route"),
        "reason_code": payload.get("reason_code"),
        "answer_present": bool(payload.get("answer")),
    }


def main():
    result = {"base": BASE, "providers": {}}
    with httpx.Client(base_url=BASE, headers={"Origin": BASE}, trust_env=False, timeout=180) as client:
        for path in ("/", "/@vite/client", "/healthz", "/readyz", "/v1/settings", "/v1/keys", "/v1/conversations"):
            result[path] = client.get(path).status_code
        result["foreign_origin"] = client.get("/v1/keys", headers={"Origin": "https://example.com"}).status_code
        keys = client.get("/v1/keys")
        keys.raise_for_status()
        configured = {item["provider"] for item in keys.json()["keys"] if item["configured"]}
        targets = [{"provider": "ollama", "model": "qwen3:4b"}]
        for provider in ("openai", "gemini", "anthropic"):
            row = result["providers"][provider] = {"configured": provider in configured}
            if provider not in configured:
                continue
            models = client.get(f"/v1/providers/{provider}/models")
            row["models_http"] = models.status_code
            connection = client.post(f"/v1/providers/{provider}/test")
            row["connection"] = summary(connection)
            if models.status_code != 200:
                continue
            items = models.json()["models"]
            primary = [item for item in items if item["tier"] == "primary"] or items
            primary.sort(key=lambda item: (not any(word in item["id"].lower() for word in ("mini", "flash", "haiku")), item["id"]))
            if primary:
                targets.append({"provider": provider, "model": primary[0]["id"]})
        for target in targets:
            provider = target["provider"]
            row = result["providers"].setdefault(provider, {})
            row["model"] = target["model"]
            try:
                single = client.post("/v1/chat", json={"message": "請回答二加二等於多少，用一句話。", "target": target})
                row["single"] = summary(single)
                created = client.post("/v1/conversations", json={"target": target})
                row["create_http"] = created.status_code
                if created.status_code != 201:
                    continue
                conversation = created.json()
                conversation_id = conversation["id"]
                try:
                    turns = []
                    for message in ("請記住這個合成測試故事的水果是蘋果，只用一句話回答。", "剛才故事的水果是什麼，只用一句話回答。"):
                        response = client.post(f"/v1/conversations/{conversation_id}/chat", json={
                            "message": message, "target": target, "request_id": str(uuid4()), "expected_revision": conversation["revision"]
                        })
                        value = response.json()
                        turn = value.get("turn", {})
                        item = summary(response)
                        item.update({"status": turn.get("status"), "route": (turn.get("result") or {}).get("route"), "error_code": turn.get("error_code"), "context": turn.get("context")})
                        turns.append(item)
                        read = client.get(f"/v1/conversations/{conversation_id}")
                        read.raise_for_status()
                        conversation = read.json()
                        if response.status_code != 200:
                            break
                    row["turns"] = turns
                    row["persisted_turns"] = len(conversation["turns"])
                finally:
                    row["cleanup_http"] = client.delete(f"/v1/conversations/{conversation_id}", params={"expected_revision": conversation["revision"]}).status_code
            except Exception as error:
                row["probe_error"] = type(error).__name__
            RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(json.dumps({"provider": provider, "result": row}, ensure_ascii=False), flush=True)
    RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
