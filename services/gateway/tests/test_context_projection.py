"""整體上下文判定的命中落在 JSON 框架或跳脫序列內時，不得把整則會話鎖成高危（context-projection）。

整體判定跑在 serialize() 產生的 JSON 上：名單字面值可能命中 `role`、`user`、`content` 等框架字，
正則可能從 `\\n` 的 `n` 起算或一路吃到 JSON 結尾。修正前 project() 一律拋例外 → CLASSIFIER_UNAVAILABLE，
覆寫重算也跟著失敗而被默默丟棄（違 ADR-0005 決策 1、3）。修正只會遮得更多、不會遮得更少。
"""

import asyncio

import pytest
from test_conversation_egress import Local, history

from hybrid_gateway.conversation_context import prepare_context, project, serialize
from hybrid_gateway.exposure import RuleSet
from hybrid_gateway.models import CREDENTIAL_PHRASE, Mark, Override, Span, Target
from hybrid_gateway.risk import content_digest

CLOUD = Target(provider="openai", model="gpt-0")


def run(coro):
    return asyncio.run(coro)


NO_RULES = RuleSet()


def prepare(turns, message, *, rules=NO_RULES, marks=(), mode=None):
    async def go():
        convo = await history(turns)
        first = await prepare_context(convo, message, Local(), "BLOCK", rules=rules, marks=list(marks))
        if mode is None:
            return first
        result = first.decision.result
        override = Override(
            mode=mode,
            content_sha256=content_digest(message, list(marks)),
            acknowledged_reason=result.reason_code,
            acknowledged_categories=result.categories,
            credential_phrase=CREDENTIAL_PHRASE,
        )
        return await prepare_context(
            convo, message, Local(), "BLOCK", rules=rules, marks=list(marks), override=override, target=CLOUD
        )

    return run(go())


@pytest.mark.parametrize(
    "message", ["請寄信\nfoo@example.test", "a\tbob@example.test", "第一行\n第二行 foo@example.test"]
)
def test_email_after_escape_is_masked_not_blocked(message):
    prepared = prepare([], message)
    result = prepared.decision.result
    assert (result.level, result.route) == ("SENSITIVE", "CLOUD_MASKED")
    assert "@example.test" not in prepared.decision.masked
    assert any("@example.test" in value for value in prepared.decision.mapping.values())


def test_history_answer_with_email_on_own_line_does_not_lock_later_turns():
    prepared = prepare([("聯絡誰？", "請洽：\nhelp@example.test")], "謝謝")
    result = prepared.decision.result
    assert result.level == "SENSITIVE"
    assert "help@example.test" not in prepared.decision.masked


@pytest.mark.parametrize("word", ["user", "role", "content", "on"])
def test_mask_list_word_in_json_framing_does_not_block(word):
    prepared = prepare([("你好", "你好！")], "hello", rules=RuleSet(mask=(word,)))
    assert prepared.decision.result.level == "SAFE"


@pytest.mark.parametrize("word", ["user", "role", "content", "assistant"])
def test_deny_list_word_only_in_framing_does_not_block(word):
    prepared = prepare([("你好", "你好！")], "hello", rules=RuleSet(deny=(word,)))
    assert prepared.decision.result.level == "SAFE"


def test_deny_list_word_in_content_still_blocks():
    prepared = prepare([("你好", "你好！")], "role play", rules=RuleSet(deny=("role",)))
    result = prepared.decision.result
    assert (result.level, result.reason_code) == ("HIGH_RISK", "USER_BLOCK")


def test_mask_list_word_in_history_content_still_masked():
    prepared = prepare([("說說 user 是誰", "user 是使用者")], "好", rules=RuleSet(mask=("user",)))
    assert prepared.decision.result.level == "SENSITIVE"
    body = prepared.decision.masked
    assert '"role":"user"' in body
    assert "說說 user" not in body and "user 是使用者" not in body


@pytest.mark.parametrize("action", ["MASK", "BLOCK"])
def test_single_letter_mark_does_not_lock_conversation(action):
    prepared = prepare([("你好", "你好！")], "Plan A 的時程", marks=[Mark(start=5, end=6, action=action)])
    result = prepared.decision.result
    if action == "MASK":
        assert result.level == "SENSITIVE"
    else:
        assert (result.level, result.reason_code) == ("HIGH_RISK", "USER_BLOCK")


def test_block_mark_conversation_can_be_overridden():
    marks = [Mark(start=5, end=6, action="BLOCK")]
    prepared = prepare([("你好", "你好！")], "Plan A 的時程", marks=marks, mode="MASK_ALL")
    assert prepared.overridden
    assert prepared.decision.result.route == "CLOUD_MASKED"


@pytest.mark.parametrize("mode", ["RAW", "MASK_ALL"])
def test_credential_override_works_in_conversation(mode):
    prepared = prepare([], "login\npassword: hunter2\nthanks", mode=mode)
    assert prepared.overridden
    assert prepared.decision.result.route == "CLOUD_MASKED"
    assert "hunter2" not in prepared.decision.masked
    # 整體判定的 PASSWORD 正則在 JSON 上不見真換行、會吃到該列結尾而多遮後文；只會多遮，列 followup。


def test_project_widens_partial_hits_and_drops_framing_only_hits():
    rows = [("user", "a\nb"), ("assistant", "xy")]
    original, boundaries = serialize(rows)
    n_index = original.index("\\n") + 1
    framing = original.index('"role"')
    spans = [
        Span(start=n_index, end=n_index + 2, type="EMAIL"),  # 從跳脫序列中間起算
        Span(start=framing, end=framing + 6, type="EMAIL"),  # 全在框架
        Span(start=boundaries[1][1], end=len(original), type="PASSWORD"),  # 吃到 JSON 結尾
    ]
    merged, masked, mapping = project(rows, original, boundaries, [[], []], spans)
    assert [(s.start, s.end) for s in merged] == [
        (boundaries[0][1], boundaries[0][3]),
        (boundaries[1][1], boundaries[1][2]),
    ]
    assert sorted(mapping.values()) == ["\nb", "y"]
    assert '"role":"user"' in masked


def test_project_still_rejects_misaligned_row_spans():
    rows = [("user", "abc")]
    original, boundaries = serialize(rows)
    with pytest.raises(ValueError):
        project(rows, original, boundaries, [[Span(start=0, end=9, type="EMAIL")]], [])


@pytest.mark.parametrize(
    ("rules", "marks"),
    [(NO_RULES, [Mark(start=0, end=6, action="BLOCK")]), (RuleSet(deny=("Falcon",)), [])],
)
def test_mask_all_still_masks_whole_rows_hit_by_list_or_mark_literal(rules, marks):
    """紅隊 M-1：整體判定不再套名單字面值後，MASK_ALL 仍須把命中名單或標記字面值的列整列遮罩，
    不得比修正前少遮（override-three-choices「整體判定 BLOCK 標示交疊的列整列遮罩」）。"""
    prepared = prepare(
        [("代號 Falcon 收購案 細節", "好的")], "Falcon 要繼續嗎", rules=rules, marks=marks, mode="MASK_ALL"
    )
    assert prepared.overridden
    body = prepared.decision.masked
    for leaked in ("收購案", "細節", "要繼續嗎", "Falcon"):
        assert leaked not in body
    assert '"content":"好的"' in body
