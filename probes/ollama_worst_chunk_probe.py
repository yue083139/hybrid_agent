"""探針：位元組封頂切塊的最壞塊（device-fit-classifier D1 實作輪）。各組取 chunk_ranges 的第一塊（成本恰觸 CHUNK_BYTES 上限），
以實際分類與偵測請求（num_ctx 取自 ollama_client 常數；num_predict 1 只量輸入，免輸出迴圈逾時）各送 3 次，記 prompt_eval_count 最大值；只用合成字元。
只連隔離 127.0.0.1:11435（OLLAMA_NO_CLOUD=1）。用法：python ollama_worst_chunk_probe.py 模型"""
import json, sys, httpx
from hybrid_gateway.classifier_prompt import OUTPUT_SCHEMA, build_request
from hybrid_gateway.injection_guard import DETECT_SCHEMA, build_detect_request
from hybrid_gateway.ollama_client import CLASSIFIER_NUM_CTX, TRUNCATION_LINE
from hybrid_gateway.risk import CHUNK_BYTES, char_cost, chunks
model = sys.argv[1]
c = httpx.Client(base_url="http://127.0.0.1:11435", timeout=300, trust_env=False)
sets = {"pua": "".join(chr(0x10FFFD - i) for i in range(3000)),
        "tag": "".join(chr(0xE0001 + (i % 0x7F)) for i in range(3000)),
        "nfc_fb2c": chr(0xFB2C) * 3000, "nfc_1d160": chr(0x1D160) * 3000,
        "zh": ("本季營收報告摘要與會議紀錄，請協助整理重點。" * 200)[:3000], "ascii": ("quarterly report summary " * 200)[:3000]}
out = {"model": model, "num_ctx": CLASSIFIER_NUM_CTX, "guard_line": TRUNCATION_LINE, "chunk_bytes": CHUNK_BYTES}
for name, text in sets.items():
    chunk = chunks(text)[0]
    out[f"{name}_chars_cost"] = [len(chunk), sum(map(char_cost, chunk))]
    for kind, build, schema in (("classifier", build_request, OUTPUT_SCHEMA), ("detector", build_detect_request, DETECT_SCHEMA)):
        counts = []
        for _ in range(3):
            d = c.post("/api/chat", json={"model": model, "messages": build(chunk).messages, "format": schema, "stream": False,
                                          "think": False, "keep_alive": "10m", "options": {"temperature": 0, "num_ctx": CLASSIFIER_NUM_CTX, "num_predict": 1}}).json()
            counts.append(d["prompt_eval_count"])
        out[f"{name}_{kind}_max"] = max(counts)
print(json.dumps(out, ensure_ascii=False))
c.post("/api/generate", json={"model": model, "keep_alive": 0})
