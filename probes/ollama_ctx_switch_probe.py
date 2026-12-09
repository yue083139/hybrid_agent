"""探針：已載入 num_ctx=8192 時，送 num_ctx=16384 的本機回答，Ollama 是替換載入還是並存第二份；
以及切回 8192 的重載時間。只用合成文字，只連隔離 127.0.0.1:11435（OLLAMA_NO_CLOUD=1、未設 OLLAMA_MAX_LOADED_MODELS）。"""
import json, time, httpx
from hybrid_gateway.classifier_prompt import OUTPUT_SCHEMA, build_request
c = httpx.Client(base_url="http://127.0.0.1:11435", timeout=300, trust_env=False)
M = "qwen3:4b"
def ps(): return [(m["name"], round(m["size_vram"]/2**30, 2), m.get("context_length")) for m in c.get("/api/ps").json()["models"]]
def classify():
    t=time.monotonic(); c.post("/api/chat", json={"model":M,"messages":build_request("短").messages,"format":OUTPUT_SCHEMA,"stream":False,"think":False,"keep_alive":"10m","options":{"temperature":0,"num_ctx":8192}}).raise_for_status(); return round(time.monotonic()-t,2)
def answer(ctx):
    t=time.monotonic(); c.post("/api/chat", json={"model":M,"messages":[{"role":"user","content":"用一句話回答：一加一等於多少？"}],"stream":False,"keep_alive":"10m","options":{"num_ctx":ctx,"num_predict":32}}).raise_for_status(); return round(time.monotonic()-t,2)
out={}
out["classify_8192_s"]=classify(); out["ps_after_classify"]=ps()
out["answer_8192_s"]=answer(8192); out["ps_after_answer_8192"]=ps()
out["answer_16384_s"]=answer(16384); out["ps_after_answer_16384"]=ps()
out["classify_back_8192_s"]=classify(); out["ps_after_back"]=ps()
print(json.dumps(out, ensure_ascii=False))
c.post("/api/generate", json={"model":M,"keep_alive":0})
