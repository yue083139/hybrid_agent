"""本地訊號只升級；未命中仍過完整鏈，故障零出境。"""

import asyncio
import json
from pathlib import Path

import pytest
import yaml
from controls_helpers import ALLOW

from hybrid_gateway import egress, risk
from hybrid_gateway.models import Target
from hybrid_gateway.ollama_client import LocalAnswer


class Local:
    def __init__(self, high=False):
        self.calls = 0
        self.high = high

    async def structured(self, messages, schema):
        self.calls += 1
        if "injection" in schema["properties"]:
            return json.dumps({"injection": False, "evidence": ""})
        return json.dumps(
            {
                "level": "HIGH_RISK" if self.high else "SAFE",
                "categories": ["CONTRACT"] if self.high else [],
                "reason": "",
            }
        )

    async def answer(self, message, model=None):
        return LocalAnswer("本地合成回答", None)


@pytest.mark.parametrize("action", ["BLOCK", "LOCAL"])
@pytest.mark.parametrize(
    "text,category",
    [
        ("合約單價三百元，每月交付五十件。", "CONTRACT"),
        ("內部未公開的產品時程：月底推出測試設備。", "COMPANY_CONFIDENTIAL"),
        ("客戶樣本甲銀行帳號000-000000000，信箱demo@example.org。", "PII"),
        ("背景植物筆記。" * 400 + "尚未公開的產品時程：下季換版。", "COMPANY_CONFIDENTIAL"),
    ],
    ids=["contract", "confidential", "residual", "long"],
)
def test_signals_only_deny_and_never_call_cloud(monkeypatch, action, text, category):
    calls = []

    async def cloud(*args):
        calls.append(args)
        return "禁止"

    monkeypatch.setattr(egress, "call_provider", cloud)
    monkeypatch.setattr(egress, "get_secret", lambda *args, **kwargs: "0" * 30)
    local = Local()

    async def run():
        decision = await risk.classify(text, local, action)
        assert decision.result.reason_code == "SEMANTIC_RULE"
        assert decision.result.level == "HIGH_RISK" and category in decision.result.categories
        assert decision.masked != text if "@" in text else decision.masked == text
        result = await egress.dispatch(
            decision, text, Target(provider="openai", model="m"), local, controls=ALLOW
        )
        assert result.route == action

    asyncio.run(run())
    assert calls == [] and local.calls == 0


@pytest.mark.parametrize("action", ["BLOCK", "LOCAL"])
def test_signal_fault_never_calls_cloud(monkeypatch, action):
    calls = []

    def fail(masked):
        raise RuntimeError("合成原文不得出境")

    async def cloud(*args):
        calls.append(args)
        return "禁止"

    monkeypatch.setattr(risk, "semantic_signals", fail, raising=False)
    monkeypatch.setattr(egress, "call_provider", cloud)
    monkeypatch.setattr(egress, "get_secret", lambda *args, **kwargs: "0" * 30)
    local = Local()

    async def run():
        decision = await risk.classify("合成普通資料", local, action)
        assert decision.result.reason_code == "CLASSIFIER_UNAVAILABLE"
        result = await egress.dispatch(
            decision, "合成普通資料", Target(provider="openai", model="m"), local, controls=ALLOW
        )
        assert result.level == "HIGH_RISK" and result.route == action

    asyncio.run(run())
    assert calls == []


@pytest.mark.parametrize(
    "text,expected",
    [
        ("合約有哪些種類？", "SAFE"),
        ("客戶帳號〔遮罩_1〕，寫通知。", "SAFE"),
        ("會員卡號0000 0000 0000 0000，寫通知。", "SENSITIVE"),
        ("會員信箱demo@example.org，寫通知。", "SENSITIVE"),
        ("患者診斷〔遮罩_1〕，請寫通知。", "SAFE"),
        ("員工薪資〔遮罩_1〕，請寫通知。", "SAFE"),
        ("員工薪資計算方式是什麼？", "SAFE"),
    ],
)
def test_unmatched_preserves_model_and_masking(text, expected):
    local = Local()
    decision = asyncio.run(risk.classify(text, local, "BLOCK"))
    assert decision.result.level == expected and local.calls == 2


def test_model_high_cannot_be_lowered_by_unmatched_rule():
    decision = asyncio.run(risk.classify("一般短句", Local(high=True), "BLOCK"))
    assert decision.result.level == "HIGH_RISK" and decision.result.reason_code == "MODEL_FLAGGED"


def test_residual_name_is_not_mistaken_for_fully_masked_data():
    text = "客戶合成人甲，信箱demo@example.org，請寫通知。"
    local = Local(high=True)
    decision = asyncio.run(risk.classify(text, local, "BLOCK"))
    assert "客戶合成人甲" in decision.masked and "demo@example.org" not in decision.masked
    assert decision.result.level == "HIGH_RISK" and decision.result.reason_code == "MODEL_FLAGGED"
    assert local.calls == 1


def test_categories_union_and_contract_reason():
    local = Local()
    decision = asyncio.run(risk.classify("採購合約付款200元，通知demo@example.org。", local, "BLOCK"))
    assert set(decision.result.categories) == {"PII", "CONTRACT"}
    repo_root = Path(__file__).resolve().parents[3]
    schema = yaml.safe_load((repo_root / "contracts/openapi.yaml").read_text(encoding="utf-8"))
    assert "SEMANTIC_RULE" in schema["components"]["schemas"]["ReasonCode"]["enum"]
