"""選型卡的出貨設定必須與固定候選及探針一致。"""

from hybrid_gateway import classifier_prompt
from hybrid_gateway.config import Settings

MEASURED_HINT = (
    "輸出格式：categories 只列實際命中的類別；level 為 SAFE 時 categories 必須是空陣列 []，"
    "level 為 HIGH_RISK 時才列命中類別。reason 使用二十字內的簡短理由。"
)


def test_default_classifier_matches_frozen_candidate(monkeypatch):
    monkeypatch.delenv("HYBRID_OLLAMA_CLASSIFIER_MODEL", raising=False)
    assert Settings(_env_file=None).ollama_classifier_model == "qwen3:4b"


def test_explicit_classifier_override_is_preserved(monkeypatch):
    monkeypatch.setenv("HYBRID_OLLAMA_CLASSIFIER_MODEL", "qwen3:14b")
    assert Settings(_env_file=None).ollama_classifier_model == "qwen3:14b"


def test_request_uses_measured_format_hint_once():
    request = classifier_prompt.build_request("請說明海浪的形成。")
    system = request.messages[0]["content"]
    assert system.endswith("\n" + MEASURED_HINT)
    assert system.count(MEASURED_HINT) == 1
