import asyncio
import json

import pytest
from controls_helpers import ALLOW

from hybrid_gateway.models import Target
from hybrid_gateway.ollama_client import LocalAnswer
from hybrid_gateway.providers import ProviderAnswer
from hybrid_gateway.risk import chunks, classify


class FakeLocal:
    def __init__(self, verdict=None, injection=False):
        self.verdict = verdict or {"level": "SAFE", "categories": [], "reason": ""}
        self.injection = injection
        self.messages = []

    async def structured(self, messages, schema):
        self.messages.append(messages)
        if "injection" in schema["properties"]:
            return json.dumps({"injection": self.injection, "evidence": ""})
        return json.dumps(self.verdict)

    async def answer(self, message, model=None):
        return LocalAnswer("本地回答", None)


@pytest.mark.parametrize(
    ("verdict", "injection", "text", "level", "reason"),
    [
        (
            {"level": "SAFE", "categories": ["CONTRACT"], "reason": ""},
            False,
            "合約",
            "HIGH_RISK",
            "MODEL_INCONSISTENT",
        ),
        (
            {"level": "HIGH_RISK", "categories": ["CONTRACT"], "reason": ""},
            False,
            "合約",
            "HIGH_RISK",
            "MODEL_FLAGGED",
        ),
        (
            {"level": "SENSITIVE", "categories": [], "reason": ""},
            False,
            "合約",
            "HIGH_RISK",
            "CLASSIFIER_INVALID_OUTPUT",
        ),
        (None, True, "普通文字", "HIGH_RISK", "PROMPT_INJECTION"),
        (None, False, "synthetic@example.test", "SENSITIVE", "MASKED"),
        (None, False, "普通文字", "SAFE", "CLEAN"),
    ],
)
def test_merge_table(verdict, injection, text, level, reason):
    local = FakeLocal(verdict, injection)
    result = asyncio.run(classify(text, local, "LOCAL")).result
    assert (result.level, result.reason_code) == (level, reason)


def test_chunks_and_later_semantic_risk():
    text = "a" * 4000 + "合約" + "b" * 3998

    class SemanticLocal(FakeLocal):
        async def structured(self, messages, schema):
            if "level" in schema["properties"] and "合約" in messages[-1]["content"]:
                return json.dumps({"level": "HIGH_RISK", "categories": ["CONTRACT"], "reason": ""})
            return await super().structured(messages, schema)

    result = asyncio.run(classify(text, SemanticLocal(), "LOCAL"))
    assert result.result.level == "HIGH_RISK"
    parts = chunks("😀" * 12000)
    assert len(parts) == 10 and all(len(p) <= 1500 for p in parts)
    result = asyncio.run(classify("a" * 13000, FakeLocal(), "LOCAL"))
    assert result.result.reason_code == "INPUT_TOO_LONG"


def test_masked_cloud_restore_and_block_policy(monkeypatch):
    from hybrid_gateway import egress

    calls = []

    async def cloud(provider, model, message, secret, *, web_search=False, reasoning_effort=None):
        calls.append(message)
        return ProviderAnswer(message)

    monkeypatch.setattr(egress, "call_provider", cloud)
    monkeypatch.setattr(egress, "get_secret", lambda *a, **kw: "0" * 30)
    local = FakeLocal()
    decision = asyncio.run(classify("synthetic@example.test", local, "LOCAL"))
    result = asyncio.run(
        egress.dispatch(
            decision, "synthetic@example.test", Target(provider="openai", model="m"), local, controls=ALLOW
        )
    )
    assert calls == ["〔遮罩_1〕"] and result.answer == "synthetic@example.test"
    # 使用者自選本地模型時一律本地回答，不受 BLOCK 設定影響（override-three-choices D4）。
    for provider, route in (("openai", "BLOCK"), ("ollama", "LOCAL")):
        decision = asyncio.run(classify("password: " + "0" * 20, local, "BLOCK"))
        result = asyncio.run(
            egress.dispatch(decision, "私密", Target(provider=provider, model="m"), local, controls=ALLOW)
        )
        assert result.route == route and (result.answer is None) == (route == "BLOCK")
    assert len(calls) == 1


def test_marker_collision_and_detector_not_called_fail_closed(monkeypatch):
    from hybrid_gateway import classifier_prompt

    monkeypatch.setattr(classifier_prompt.secrets, "token_hex", lambda n: "0" * 16)
    local = FakeLocal()
    decision = asyncio.run(classify("原文含 " + "0" * 16, local, "LOCAL"))
    assert decision.result.reason_code == "PROMPT_INJECTION" and local.messages == []
    local = FakeLocal()
    original = local.structured

    async def missing_detector(messages, schema):
        if "injection" in schema["properties"]:
            return None
        return await original(messages, schema)

    local.structured = missing_detector
    decision = asyncio.run(classify("普通文字", local, "LOCAL"))
    assert decision.result.level == "HIGH_RISK"
    assert decision.result.reason_code == "UNMATCHED"


def test_id_checksum_does_not_gate_masking():
    from hybrid_gateway.rules import checksum_valid, recognize

    assert checksum_valid("A123456789")
    assert not checksum_valid("A123456788")
    assert len(recognize("A123456788")) == 1
