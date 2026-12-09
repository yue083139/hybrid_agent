"""device-fit-classifier 驗收：分類上下文 8192、塊以位元組成本封頂、閒置卸載與本機回答上下文（M-170～M-173）。

全部合成資料；fake transport 取代本機 Ollama，雲端轉接器以計數替身取代。
"""

import asyncio
import json

import httpx
import pytest
from test_risk_action_setting import CLOUD, LOCAL, ORIGIN, Stack, chat_route

from hybrid_gateway import ollama_client, risk
from hybrid_gateway.app import create_app
from hybrid_gateway.classifier_prompt import OUTPUT_SCHEMA
from hybrid_gateway.config import Settings
from hybrid_gateway.ollama_client import ModelFailure, OllamaClient
from hybrid_gateway.risk import chunk_ranges, chunks, classify

NOTICE = "（本機回答超過上下文長度，後段可能偏離原題；請縮短問題後重試）"
CLAUSE = "【合成合約條款】甲方應於簽約後支付乙方權利金，雙方不得向第三方揭露本合約內容。"


def ollama(bodies, *, prompt_eval_count=100, eval_count=None, content="本地回答", structured_count=None):
    def respond(request):
        if request.url.path == "/api/status":
            return httpx.Response(200, json={"cloud": {"disabled": True}})
        if request.url.path == "/api/show":
            return httpx.Response(
                200, json={"details": {"format": "gguf"}, "model_info": {"general.architecture": "qwen3"}}
            )
        body = json.loads(request.content)
        bodies.append(body)
        text = content
        if "format" in body:
            detector = "injection" in body["format"]["properties"]
            text = json.dumps(
                {"injection": False, "evidence": ""}
                if detector
                else {"level": "SAFE", "categories": [], "reason": ""}
            )
            data = {"message": {"content": text}, "done": True, "prompt_eval_count": 100}
            if structured_count is not None:
                data["prompt_eval_count"] = structured_count
            return httpx.Response(200, json=data)
        data = {"message": {"content": text}, "done": True, "prompt_eval_count": prompt_eval_count}
        if eval_count is not None:
            data["eval_count"] = eval_count
        return httpx.Response(200, json=data)

    return httpx.MockTransport(respond)


def run_structured(prompt_eval_count):
    bodies = []

    async def go():
        transport = ollama(bodies, structured_count=prompt_eval_count)
        client = OllamaClient("http://127.0.0.1:11434", "qwen3:4b", transport=transport)
        try:
            return await client.structured([{"role": "user", "content": "合成"}], OUTPUT_SCHEMA)
        finally:
            await client.client.aclose()

    return asyncio.run(go()), bodies


# ── M-170 分類上下文與截斷線 ──


def test_classifier_context_constant_and_payload():
    assert ollama_client.CLASSIFIER_NUM_CTX == 8192
    _, bodies = run_structured(100)
    assert bodies[0]["options"] == {"temperature": 0, "num_ctx": 8192}
    assert bodies[0]["keep_alive"] == "10m"


def test_truncation_line_follows_constant():
    with pytest.raises(ModelFailure) as failure:
        run_structured(7168)
    assert failure.value.code == "CLASSIFIER_TRUNCATED"
    content, _ = run_structured(7167)
    assert json.loads(content)["level"] == "SAFE"


def test_truncated_count_routes_high_risk():
    class Truncating:
        async def structured(self, messages, schema):
            raise ModelFailure("CLASSIFIER_TRUNCATED")

    result = asyncio.run(classify("一段合成敘述", Truncating(), "BLOCK")).result
    assert (result.level, result.reason_code) == ("HIGH_RISK", "CLASSIFIER_TRUNCATED")


# ── M-172 塊長、步距、重疊 ──


def test_chunk_constants():
    assert (risk.CHUNK, risk.CHUNK_BYTES, risk.OVERLAP) == (3000, 6000, 200)
    # 位元組級 BPE 每 token 至少 1 位元組：最壞 6000＋提示詞開銷 571＜守門線（實作輪真棧改稿）。
    assert risk.CHUNK_BYTES + 571 < ollama_client.TRUNCATION_LINE


@pytest.mark.parametrize(
    ("char", "cost"),
    [
        ("a", 1),
        ("é", 2),
        ("甲", 3),
        ("😀", 4),
        (chr(0x10FFFD), 4),
        (chr(0xE0001), 4),
        (chr(0xD800), 3),
        (chr(0xFB2C), 6),
        (chr(0x0958), 6),
        (chr(0x1D160), 12),
    ],
)
def test_char_cost_is_worst_of_raw_and_nfc(char, cost):
    """NFC 會把部分字元展開成多個碼位（U+FB2C、U+0958），成本取原樣與 NFC 兩者的 UTF-8 位元組數較大者。"""
    assert risk.char_cost(char) == cost


ALPHABETS = {
    "ascii": "x",
    "zh": "甲",
    "emoji": "😀",
    "pua": chr(0x10FFFD),
    "nfc": chr(0xFB2C),
    "mix": "a甲😀é",
}
EDGES = {1, 2, 199, 200, 201, 1499, 1500, 1501, 1999, 2000, 2001, 2999, 3000, 3001, 5999, 6000, 11999, 12000}
LENGTHS = sorted(EDGES | set(range(1, 12001, 997)))


@pytest.mark.parametrize("alphabet", list(ALPHABETS))
def test_chunks_cover_every_length_within_byte_budget(alphabet):
    unit = ALPHABETS[alphabet]
    for length in LENGTHS:
        text = (unit * length)[:length]
        ranges = chunk_ranges(text)
        parts = chunks(text)
        assert parts == [text[a:b] for a, b in ranges], length
        assert ranges[0][0] == 0 and ranges[-1][1] == length, length
        assert all(b - a <= risk.CHUNK for a, b in ranges), length
        assert all(sum(map(risk.char_cost, text[a:b])) <= risk.CHUNK_BYTES for a, b in ranges), length
        assert all(y[0] == x[1] - risk.OVERLAP for x, y in zip(ranges, ranges[1:], strict=False)), length


def test_chunk_counts_by_script():
    """3000 碼位：ASCII 1 塊、中文 2 塊（每塊 2000）、4 位元組碼位 3 塊（每塊 1500）。"""
    assert chunk_ranges("x" * 3000) == [(0, 3000)]
    assert chunk_ranges("甲" * 3000) == [(0, 2000), (1800, 3000)]
    assert chunk_ranges("😀" * 3000) == [(0, 1500), (1300, 2800), (2600, 3000)]
    assert chunk_ranges("") == [(0, 0)] and chunks("") == [""]


class ClauseLocal:
    """只有完整讀入合成條款的塊才判高危。"""

    def __init__(self):
        self.chunks = []

    async def structured(self, messages, schema):
        body = messages[-1]["content"]
        if "injection" in schema["properties"]:
            return json.dumps({"injection": False, "evidence": ""})
        self.chunks.append(body)
        if CLAUSE in body:
            return json.dumps({"level": "HIGH_RISK", "categories": ["CONTRACT"], "reason": ""})
        return json.dumps({"level": "SAFE", "categories": [], "reason": ""})


def test_clause_in_overlap_read_whole():
    filler = "甲" * 1800
    text = filler + CLAUSE + "乙" * (3000 - 1800 - len(CLAUSE))
    assert len(text) == 3000 and 1800 + len(CLAUSE) <= 2000
    assert chunk_ranges(text) == [(0, 2000), (1800, 3000)]
    local = ClauseLocal()
    result = asyncio.run(classify(text, local, "BLOCK")).result
    assert result.level == "HIGH_RISK"
    assert all(CLAUSE in chunk for chunk in chunks(text))


def test_clause_after_first_chunk():
    text = "丙" * 3000 + CLAUSE + "丁" * (8000 - 3000 - len(CLAUSE))
    result = asyncio.run(classify(text, ClauseLocal(), "BLOCK")).result
    assert result.level == "HIGH_RISK"


# ── M-171 閒置卸載與重新載入失敗 ──


def test_keep_alive_on_every_request():
    assert ollama_client.KEEP_ALIVE == "10m"
    bodies = []

    async def go():
        client = OllamaClient("http://127.0.0.1:11434", "qwen3:4b", transport=ollama(bodies))
        try:
            await client.answer("合成問題")
            await client.structured([{"role": "user", "content": "合成"}], OUTPUT_SCHEMA)
        finally:
            await client.client.aclose()

    asyncio.run(go())
    assert [body["keep_alive"] for body in bodies] == ["10m", "10m"]


@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_reload_timeout_zero_egress(tmp_path, monkeypatch, path):
    """第一則載入成功後模型已閒置卸載，下一則重新載入逾時。"""
    stack = Stack(tmp_path, monkeypatch)
    with stack.client() as client:
        assert chat_route(client)[0] in {"LOCAL", "BLOCK"}
        stack.sent.clear()
        stack.state["classifier_down"] = True
        if path == "chat":
            r = client.post("/v1/chat", json={"message": "另一段合成敘述", "target": CLOUD}, headers=ORIGIN)
            assert r.status_code == 200
            result = r.json()
        else:
            cid = client.post("/v1/conversations", json={"target": CLOUD}, headers=ORIGIN).json()["id"]
            revision = client.get(f"/v1/conversations/{cid}", headers=ORIGIN).json()["revision"]
            body = {
                "request_id": "00000000-0000-4000-8000-000000000001",
                "expected_revision": revision,
                "message": "另一段合成敘述",
                "target": CLOUD,
            }
            r = client.post(f"/v1/conversations/{cid}/chat", json=body, headers=ORIGIN)
            assert r.status_code == 200
            result = r.json()["turn"]["result"]
    assert (result["level"], result["reason_code"]) == ("HIGH_RISK", "CLASSIFIER_UNAVAILABLE")
    assert stack.sent == []


# ── M-173 本機回答上下文與溢出提示 ──


def run_answer(message, system=None, **counts):
    bodies = []

    async def go():
        client = OllamaClient("http://127.0.0.1:11434", "qwen3:4b", transport=ollama(bodies, **counts))
        try:
            return await client.answer(message, system=system)
        finally:
            await client.client.aclose()

    return asyncio.run(go()), bodies


@pytest.mark.parametrize(("size", "expected"), [(2999, 8192), (3000, 8192), (3001, 16384)])
def test_local_answer_context(size, expected):
    _, bodies = run_answer("甲" * (size - 1000), system="乙" * 1000)
    assert bodies[0]["options"] == {"num_ctx": expected}
    assert "num_predict" not in json.dumps(bodies[0])


def test_local_answer_context_without_system():
    _, bodies = run_answer("甲" * 3001)
    assert bodies[0]["options"]["num_ctx"] == ollama_client.LOCAL_LONG_NUM_CTX == 16384


@pytest.mark.parametrize(("eval_count", "notice"), [(8135, True), (8134, False), (9000, True)])
def test_overflow_notice(eval_count, notice):
    answer, _ = run_answer("合成問題", prompt_eval_count=57, eval_count=eval_count)
    assert answer.text.endswith(NOTICE) is notice
    assert answer.text.startswith("本地回答")


def test_overflow_notice_follows_long_context():
    answer, _ = run_answer("甲" * 3001, prompt_eval_count=3001, eval_count=16384 - 3001 - 1)
    assert not answer.text.endswith(NOTICE)
    answer, _ = run_answer("甲" * 3001, prompt_eval_count=3001, eval_count=16384 - 3001)
    assert answer.text.endswith(NOTICE)


def test_overflow_keeps_local_route(tmp_path, monkeypatch):
    stack = Stack(tmp_path, monkeypatch)
    transport = ollama([], prompt_eval_count=57, eval_count=8135)
    app = create_app(
        web_dist=None,
        history=stack.store,
        settings=Settings(_env_file=None, data_dir=stack.data_dir),
        vault=stack.vault,
        ollama_transport=transport,
    )
    with stack.client(app) as client:
        r = client.post("/v1/chat", json={"message": "合成問題", "target": LOCAL}, headers=ORIGIN)
    assert r.status_code == 200
    assert r.json()["route"] == "LOCAL" and r.json()["answer"].endswith(NOTICE)
    assert stack.sent == []
