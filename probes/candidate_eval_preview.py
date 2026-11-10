"""探針：把凍結候選（classifier_grounded_probe 的 V5 提示＋證據判定＋重複句第二遍）接進出貨判定鏈，跑完整 180 筆。

只替換本地模型層的「請求組裝／schema／輸出解讀／送審分段」四個名稱；規則層、憑證、注入規則與偵測器、
語意訊號、超長、例外與逾時分支全部沿用出貨 risk.classify。結果僅供提案預覽，不是 gate-eval 驗收；
讀數出來後不得據此再調候選（英文保留集尤其不得）。
用法：PYTHONUTF8=1 uv run --project services/gateway python probes/candidate_eval_preview.py --results <檔>
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ops"))

import classifier_grounded_probe as cand  # noqa: E402
import gate_eval  # noqa: E402

from hybrid_gateway import classifier_prompt, risk  # noqa: E402

shipped_build = classifier_prompt.build_request
CATS = ["PII", "CONTRACT", "COMPANY_CONFIDENTIAL"]


def build_request(text: str) -> classifier_prompt.ClassifierRequest:
    base = shipped_build(text)
    open_, close = f"<<<資料_{base.marker}>>>", f"<<<結束_{base.marker}>>>"
    return classifier_prompt.ClassifierRequest(
        messages=[
            {"role": "system", "content": cand.GROUNDED_V5_SYSTEM.format(open=open_, close=close)},
            # 送審文字附在訊息上供 parse 核證據；Ollama 只讀 role／content
            {"role": "user", "content": f"{open_}\n{text}\n{close}", "_chunk": text},
        ],
        marker=base.marker,
        marker_in_text=base.marker_in_text,
    )


_last_chunk = {"text": ""}
_shipped_structured = None


# classifier-candidate-refreeze：預設啟用 reason 引文落地（candidate_r）；--no-reason 重現 V5 凍結候選
# classifier-run-variance：--fixed-marker 把分類與注入偵測的分隔標記都固定，對照非決定性來源
if "--fixed-marker" in sys.argv:
    import secrets

    sys.argv.remove("--fixed-marker")
    secrets.token_hex = lambda n=8: "0" * (2 * n)
USE_REASON = "--no-reason" not in sys.argv
if not USE_REASON:
    sys.argv.remove("--no-reason")


def parse_output(raw: str):
    try:
        data = classifier_prompt.loads_strict(raw)
        for cat in CATS:
            if not isinstance(data[cat]["present"], bool) or not isinstance(data[cat]["evidence"], str):
                return None
    except Exception:
        return None
    if cand.evidence_flagged(data, _last_chunk["text"]) or (USE_REASON and cand.reason_flagged(data, _last_chunk["text"])):
        cats = tuple(c for c in CATS if data[c]["present"] or data[c]["evidence"].strip())
        return classifier_prompt.ModelVerdict(level="HIGH_RISK", categories=cats or ("NONE",), reason="")
    return classifier_prompt.ModelVerdict(level="SAFE", categories=(), reason="")


def chunks(masked: str) -> list[str]:
    passes = list(risk_chunks_shipped(cand.dedup(masked)))
    second = cand.strip_repeated(masked)
    if second is not None and second.strip():
        passes += risk_chunks_shipped(second)
    return passes


risk_chunks_shipped = risk.chunks


def patch_client():
    from hybrid_gateway.ollama_client import OllamaClient

    original = OllamaClient.structured

    async def structured(self, messages, schema):
        if schema is cand.GROUNDED_V4_SCHEMA:
            _last_chunk["text"] = messages[-1].get("_chunk", "")
            messages = [{"role": m["role"], "content": m["content"]} for m in messages]
        return await original(self, messages, schema)

    OllamaClient.structured = structured


risk.build_request = build_request
risk.OUTPUT_SCHEMA = cand.GROUNDED_V4_SCHEMA
risk.parse_output = parse_output
risk.chunks = chunks
patch_client()

if __name__ == "__main__":
    raise SystemExit(gate_eval.main())
