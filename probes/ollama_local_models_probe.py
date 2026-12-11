"""local-model-picker 提案期探針：本機 Ollama 已安裝模型的清單與本機檢查欄位。

只呼叫 /api/status、/api/tags、/api/show（皆不載入模型、不佔顯卡），結束前以 /api/ps 確認沒有模型被載入。
用法：uv run --project services/gateway python probes/ollama_local_models_probe.py
"""

import json
import re
import urllib.request

BASE = "http://127.0.0.1:11434"
# 契約 N13：target.model 限 ^[A-Za-z0-9._:-]{1,128}$
MODEL_ID = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def get(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(BASE + path, data, {"content-type": "application/json"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def main():
    print("status:", json.dumps(get("/api/status"), ensure_ascii=False))
    for item in get("/api/tags")["models"]:
        name = item.get("name")
        show = get("/api/show", {"model": name})
        details = show.get("details") or {}
        print(
            json.dumps(
                {
                    "name": name,
                    "id_ok": bool(MODEL_ID.match(name or "")),
                    "remote_host": show.get("remote_host"),
                    "remote_model": show.get("remote_model"),
                    "format": details.get("format"),
                    "model_info": bool(show.get("model_info")),
                    "capabilities": show.get("capabilities"),
                    "parameter_size": details.get("parameter_size"),
                },
                ensure_ascii=False,
            )
        )
    print("loaded_after:", [m.get("name") for m in get("/api/ps").get("models", [])])


if __name__ == "__main__":
    main()
