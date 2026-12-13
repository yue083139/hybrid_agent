"""自訂指示的附帶、fail-closed、標記比對、占位符與本機回答（custom-instructions D1～D7）。

只用合成文字；雲端一律以假轉接器替換並記錄全部參數，本機 Ollama 以 MockTransport 替換。
"""

import logging
import re
from uuid import uuid4

import pytest
from instructions_helpers import (
    CLOUD,
    LOCAL,
    NO_SYSTEM,
    ORIGIN,
    FakeOllama,
    build,
    put_instructions,
)
from test_block_review import digest

from hybrid_gateway import egress

SAFE_TEXT = "合成指示：回答一律使用繁體中文，語氣簡潔，先給結論再說明理由。"
MARKER = "合成指示"
SECRET_PROJECT = "我在合成公司藍鯨科技上班，負責未公開的產品路線圖規劃。"
CODE_WORD = "藍鯨"
SAFE_MESSAGE = "請解釋光合作用的原理。"
RISKY_MESSAGE = "這份合約的付款條款為每月 30 萬元"


def chat(client, message, target=CLOUD, **extra):
    response = client.post("/v1/chat", json={"message": message, "target": target, **extra}, headers=ORIGIN)
    assert response.status_code == 200, response.text
    return response.json()


def new_conversation(client, target=CLOUD):
    return client.post("/v1/conversations", json={"target": target}, headers=ORIGIN).json()["id"]


def converse(client, cid, message, target=CLOUD, **extra):
    revision = client.get(f"/v1/conversations/{cid}", headers=ORIGIN).json()["revision"]
    payload = {
        "request_id": str(uuid4()),
        "expected_revision": revision,
        "message": message,
        "target": target,
        **extra,
    }
    response = client.post(f"/v1/conversations/{cid}/chat", json=payload, headers=ORIGIN)
    assert response.status_code == 200, response.text
    return response.json()["turn"]["result"]


def send(client, path, message, target=CLOUD, **extra):
    if path == "chat":
        return chat(client, message, target, **extra)
    return converse(client, new_conversation(client, target), message, target, **extra)


def mark(message, word, action):
    start = message.index(word)
    return {"start": start, "end": start + len(word), "action": action}


# ── D2：等級對應的處置 ──


@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_safe_instruction_attached_as_system(tmp_path, monkeypatch, path):
    client, _, cloud, _ = build(tmp_path, monkeypatch)
    with client:
        put_instructions(client, SAFE_TEXT)
        result = send(client, path, SAFE_MESSAGE)
    assert result["route"] == "CLOUD" and result["instructions_status"] == "APPLIED"
    assert len(cloud.calls) == 1 and cloud.calls[0]["system"] == SAFE_TEXT
    assert SAFE_TEXT not in cloud.calls[0]["message"]


@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_no_or_disabled_instruction_sends_no_system(tmp_path, monkeypatch, path):
    client, _, cloud, _ = build(tmp_path, monkeypatch)
    with client:
        first = send(client, path, SAFE_MESSAGE)
        put_instructions(client, SAFE_TEXT, enabled=False)
        second = send(client, path, SAFE_MESSAGE)
    assert first["instructions_status"] == second["instructions_status"] == "NONE"
    assert [c["system"] for c in cloud.calls] == [None, None]


@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_high_risk_instruction_withheld_message_sent(tmp_path, monkeypatch, path):
    client, _, cloud, _ = build(tmp_path, monkeypatch)
    with client:
        put_instructions(client, SECRET_PROJECT)
        result = send(client, path, SAFE_MESSAGE)
    # 指示高危不連坐訊息（D8）
    assert result["level"] == "SAFE" and result["route"] == "CLOUD"
    assert result["instructions_status"] == "WITHHELD"
    assert len(cloud.calls) == 1 and cloud.calls[0]["system"] is None
    assert CODE_WORD not in cloud.serialized()


def test_sensitive_instruction_masked(tmp_path, monkeypatch):
    client, _, cloud, _ = build(tmp_path, monkeypatch)
    with client:
        put_instructions(client, "署名請用 alice@example.com")
        result = chat(client, SAFE_MESSAGE)
    assert result["instructions_status"] == "APPLIED_MASKED"
    assert "alice@example.com" not in cloud.serialized() and "〔遮罩_" in cloud.calls[0]["system"]


def test_high_risk_message_still_zero_egress(tmp_path, monkeypatch):
    client, _, cloud, _ = build(tmp_path, monkeypatch)
    with client:
        put_instructions(client, SAFE_TEXT)
        result = chat(client, RISKY_MESSAGE)
    assert result["level"] == "HIGH_RISK" and cloud.calls == []


# ── D3：fail-closed ──


@pytest.mark.parametrize("path", ["chat", "conversation"])
@pytest.mark.parametrize("failure", ["timeout", "invalid", "rules"])
def test_instruction_judge_failure_withholds(tmp_path, monkeypatch, path, failure):
    fake = FakeOllama()
    client, _, cloud, store = build(tmp_path, monkeypatch, fake=fake)
    with client:
        store.put_instructions(SAFE_TEXT, True)
        if failure == "timeout":
            fake.fail_on = {MARKER}
        elif failure == "invalid":
            fake.garbage_on = {MARKER}
        else:
            from hybrid_gateway import instructions

            monkeypatch.setattr(instructions, "prepare_exposure", _raise)
        result = send(client, path, SAFE_MESSAGE)
    assert result["instructions_status"] == "WITHHELD"
    assert len(cloud.calls) == 1 and cloud.calls[0]["system"] is None
    assert MARKER not in cloud.serialized()


def _raise(*args, **kwargs):
    raise RuntimeError("合成")


def test_vault_read_failure_withholds(tmp_path, monkeypatch):
    client, _, cloud, store = build(tmp_path, monkeypatch)
    with client:
        store.put_instructions(SAFE_TEXT, True)
        monkeypatch.setattr(type(store), "get_instructions", lambda self: _raise())
        result = chat(client, SAFE_MESSAGE)
    assert result["instructions_status"] == "WITHHELD" and cloud.calls[0]["system"] is None


@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_message_judge_failure_no_override_zero_egress(tmp_path, monkeypatch, path):
    fake = FakeOllama()
    client, _, cloud, _ = build(tmp_path, monkeypatch, fake=fake)
    with client:
        put_instructions(client, SAFE_TEXT)
        fake.down = True
        result = send(client, path, SAFE_MESSAGE)
    assert result["level"] == "HIGH_RISK" and cloud.calls == []


def test_failure_verdict_not_cached_end_to_end(tmp_path, monkeypatch):
    fake = FakeOllama()
    client, _, cloud, store = build(tmp_path, monkeypatch, fake=fake)
    with client:
        store.put_instructions(SAFE_TEXT, True)
        fake.fail_on = {MARKER}
        first = chat(client, SAFE_MESSAGE)
        fake.fail_on = set()
        second = chat(client, SAFE_MESSAGE)
    assert first["instructions_status"] == "WITHHELD" and second["instructions_status"] == "APPLIED"
    assert [c["system"] for c in cloud.calls] == [None, SAFE_TEXT]


# ── D1：快取與名單、標記 ──


def test_cache_hit_and_message_classification_excludes_instruction(tmp_path, monkeypatch):
    client, fake, _, _ = build(tmp_path, monkeypatch)
    with client:
        put_instructions(client, SAFE_TEXT)
        before = len(fake.classification_texts())
        chat(client, SAFE_MESSAGE)
        chat(client, SAFE_MESSAGE)
    during = fake.classification_texts()[before:]
    assert during and all(SAFE_MESSAGE in t for t in during)
    assert not any(MARKER in t for t in during)


def test_reclassify_excludes_message(tmp_path, monkeypatch):
    client, fake, _, store = build(tmp_path, monkeypatch)
    with client:
        store.put_instructions(SAFE_TEXT, True)
        chat(client, SAFE_MESSAGE)
    texts = fake.classification_texts()
    assert any(MARKER in t for t in texts)
    for text in texts:
        assert not (MARKER in text and SAFE_MESSAGE in text)


def test_rules_change_triggers_reclassify(tmp_path, monkeypatch):
    client, fake, cloud, _ = build(tmp_path, monkeypatch)
    with client:
        put_instructions(client, SAFE_TEXT)
        client.post("/v1/rules", json={"list": "deny", "text": "繁體中文"}, headers=ORIGIN)
        before = len(fake.classification_texts())
        result = chat(client, SAFE_MESSAGE)
    assert result["instructions_status"] == "WITHHELD" and cloud.calls[0]["system"] is None
    # 名單變更後快取不中：deny 命中由確定性層短路，不必再呼叫模型，但結果已重算
    assert "繁體中文" not in cloud.serialized()
    assert len(fake.classification_texts()) >= before


def test_message_mask_mark_masks_instruction_chat(tmp_path, monkeypatch):
    client, _, cloud, _ = build(tmp_path, monkeypatch)
    message = f"請介紹{CODE_WORD}的進度"
    with client:
        put_instructions(client, f"合成指示：專案代號是{CODE_WORD}，回答請簡短。")
        result = chat(client, message, marks=[mark(message, CODE_WORD, "MASK")])
    assert result["instructions_status"] == "APPLIED_MASKED"
    assert CODE_WORD not in cloud.serialized()


def test_message_mask_mark_masks_instruction_conversation(tmp_path, monkeypatch):
    client, _, cloud, _ = build(tmp_path, monkeypatch)
    first = f"請記住{CODE_WORD}這個代號"
    with client:
        put_instructions(client, f"合成指示：專案代號是{CODE_WORD}，回答請簡短。")
        cid = new_conversation(client)
        converse(client, cid, first, marks=[mark(first, CODE_WORD, "MASK")])
        result = converse(client, cid, SAFE_MESSAGE)
    assert result["instructions_status"] == "APPLIED_MASKED"
    assert CODE_WORD not in cloud.serialized()


@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_deny_mark_withholds_instruction_even_with_override(tmp_path, monkeypatch, path):
    client, _, cloud, _ = build(tmp_path, monkeypatch)
    message = f"{CODE_WORD} 的季度說明請整理"
    marks = [mark(message, CODE_WORD, "BLOCK")]
    with client:
        put_instructions(client, f"合成指示：專案代號是{CODE_WORD}，回答請簡短。")
        if path == "chat":
            first = chat(client, message, marks=marks)
        else:
            cid = new_conversation(client)
            first = converse(client, cid, message, marks=marks)
        assert first["level"] == "HIGH_RISK"
        override = {
            "mode": "MASK_ALL",
            "content_sha256": digest(message, marks),
            "acknowledged_reason": first["reason_code"],
            "acknowledged_categories": first["categories"],
        }
        if path == "chat":
            result = chat(client, message, marks=marks, override=override)
        else:
            result = converse(client, cid, message, marks=marks, override=override)
    assert result["reason_code"] == "USER_OVERRIDE" and len(cloud.calls) == 1
    assert result["instructions_status"] == "WITHHELD" and cloud.calls[0]["system"] is None
    assert CODE_WORD not in cloud.serialized()


# ── D5：占位符雙向避開 ──


def test_instruction_and_message_placeholders_disjoint(tmp_path, monkeypatch):
    client, _, cloud, _ = build(tmp_path, monkeypatch)
    instruction = "署名請用 alice@example.com"
    message = "請寫信給 bob@example.com"
    cloud.reply_with = lambda call: call["system"] + "|" + call["message"]
    with client:
        put_instructions(client, instruction)
        result = chat(client, message)
    system, sent = cloud.calls[0]["system"], cloud.calls[0]["message"]
    pattern = re.compile("〔遮罩_[0-9]+〕")
    assert set(pattern.findall(system)) and set(pattern.findall(sent))
    assert not set(pattern.findall(system)) & set(pattern.findall(sent))
    assert result["answer"] == instruction + "|" + message


@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_literal_placeholder_in_instruction_not_restored(tmp_path, monkeypatch, path):
    client, _, cloud, _ = build(tmp_path, monkeypatch)
    literal = "〔遮罩_1〕"
    cloud.reply = literal
    with client:
        put_instructions(client, f"合成指示：保留字樣{literal}不要改。")
        result = send(client, path, "請寫信給 bob@example.com")
    assert literal not in cloud.calls[0]["message"] and result["answer"] == literal


# ── D7：本機回答同口徑 ──


def test_local_answer_gets_safe_instruction(tmp_path, monkeypatch):
    client, fake, cloud, _ = build(tmp_path, monkeypatch)
    with client:
        put_instructions(client, SAFE_TEXT)
        result = chat(client, SAFE_MESSAGE, target=LOCAL)
    body = fake.local_bodies()[-1]
    assert body["messages"][0] == {"role": "system", "content": SAFE_TEXT}
    assert result["route"] == "LOCAL" and result["instructions_status"] == "APPLIED" and cloud.calls == []


def language_system(client, value):
    """answer-language D9：system 只可能是空或該偏好的固定句，指示文字一律不在其中。"""
    if value != "NONE":
        r = client.put("/v1/answer-language", json={"language": value}, headers=ORIGIN)
        assert r.status_code == 200, r.text
    return egress.LANGUAGE_LINES[value]


@pytest.mark.parametrize("language", ["NONE", "ZH_HANT"])
def test_local_answer_withholds_high_risk_instruction(tmp_path, monkeypatch, language):
    client, fake, cloud, _ = build(tmp_path, monkeypatch)
    with client:
        line = language_system(client, language)
        put_instructions(client, SECRET_PROJECT)
        result = chat(client, SAFE_MESSAGE, target=LOCAL)
    body = fake.local_bodies()[-1]
    systems = [m["content"] for m in body["messages"] if m["role"] == "system"]
    assert systems == ([line] if line else [])
    assert CODE_WORD not in str(body) and result["answer"].endswith(line or NO_SYSTEM)
    assert result["instructions_status"] == "WITHHELD" and cloud.calls == []


def test_local_sensitive_instruction_masked_and_restored(tmp_path, monkeypatch):
    client, fake, _, _ = build(tmp_path, monkeypatch)
    instruction = "署名請用 alice@example.com"
    with client:
        put_instructions(client, instruction)
        result = chat(client, SAFE_MESSAGE, target=LOCAL)
    system = fake.local_bodies()[-1]["messages"][0]["content"]
    assert "alice@example.com" not in system
    assert result["instructions_status"] == "APPLIED_MASKED" and result["answer"].endswith(instruction)


@pytest.mark.parametrize("language", ["NONE", "ZH_HANT"])
def test_local_then_cloud_context_has_no_instruction(tmp_path, monkeypatch, language):
    # 假 Ollama 回聲 system：若 D7 退回「本機附原文」，第一輪回答會含機密詞並進入第二輪上下文。
    client, _, cloud, _ = build(tmp_path, monkeypatch)
    with client:
        line = language_system(client, language)
        put_instructions(client, SECRET_PROJECT)
        cid = new_conversation(client, LOCAL)
        first = converse(client, cid, SAFE_MESSAGE, target=LOCAL)
        assert first["route"] == "LOCAL" and CODE_WORD not in first["answer"]
        revision = client.get(f"/v1/conversations/{cid}", headers=ORIGIN).json()["revision"]
        patched = client.patch(
            f"/v1/conversations/{cid}", json={"expected_revision": revision, "target": CLOUD}, headers=ORIGIN
        )
        assert patched.status_code == 200, patched.text
        second = converse(client, cid, "再補充一點細節。")
    assert second["route"] == "CLOUD" and len(cloud.calls) == 1
    assert cloud.calls[0]["system"] == line and CODE_WORD not in cloud.serialized()


def test_status_none_when_local_unavailable(tmp_path, monkeypatch):
    fake = FakeOllama()
    client, _, _, _ = build(tmp_path, monkeypatch, fake=fake)
    with client:
        put_instructions(client, SAFE_TEXT)
        fake.local_down = True
        result = chat(client, RISKY_MESSAGE)
    assert result["route"] == "BLOCK" and result["reason_code"] == "LOCAL_UNAVAILABLE"
    assert result["instructions_status"] == "NONE"


# ── D9：日誌 ──


def test_request_log_has_status_not_text(tmp_path, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    fake = FakeOllama()
    client, _, cloud, _ = build(tmp_path, monkeypatch, fake=fake)

    async def broken(*args, **kwargs):
        raise RuntimeError(SECRET_PROJECT)

    with client:
        put_instructions(client, SECRET_PROJECT)
        chat(client, SAFE_MESSAGE)
        client.put(
            "/v1/custom-instructions", json={"text": SECRET_PROJECT * 40, "enabled": True}, headers=ORIGIN
        )
        fake.fail_on = {CODE_WORD}
        chat(client, SAFE_MESSAGE)
        from hybrid_gateway import egress

        monkeypatch.setattr(egress, "call_provider", broken)
        client.post("/v1/chat", json={"message": SAFE_MESSAGE, "target": CLOUD}, headers=ORIGIN)
    lines = [r.getMessage() for r in caplog.records]
    assert any(line.endswith("instructions=WITHHELD") for line in lines)
    joined = "\n".join(lines)
    for i in range(len(SECRET_PROJECT) - 2):
        assert SECRET_PROJECT[i : i + 3] not in joined


@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_override_recompute_avoids_instruction_literal_placeholder(tmp_path, monkeypatch, path):
    # 覆寫重算（MASK_ALL）的訊息遮罩也必須避開指示原文的占位符字樣（實作輪紅隊發現 1）。
    client, _, cloud, _ = build(tmp_path, monkeypatch)
    literal = "〔遮罩_1〕"
    cloud.reply = literal
    message = f"{CODE_WORD} 的信請寄給 bob@example.com"
    marks = [mark(message, CODE_WORD, "BLOCK")]
    with client:
        put_instructions(client, f"合成指示：保留字樣{literal}不要改。")
        if path == "chat":
            first = chat(client, message, marks=marks)
        else:
            cid = new_conversation(client)
            first = converse(client, cid, message, marks=marks)
        assert first["level"] == "HIGH_RISK"
        override = {
            "mode": "MASK_ALL",
            "content_sha256": digest(message, marks),
            "acknowledged_reason": first["reason_code"],
            "acknowledged_categories": first["categories"],
        }
        if path == "chat":
            result = chat(client, message, marks=marks, override=override)
        else:
            result = converse(client, cid, message, marks=marks, override=override)
    assert result["reason_code"] == "USER_OVERRIDE" and len(cloud.calls) == 1
    sent = cloud.calls[0]["message"]
    assert "〔遮罩_" in sent and literal not in sent
    assert CODE_WORD not in sent and "bob@example.com" not in sent
    assert cloud.calls[0]["system"] is not None and literal in cloud.calls[0]["system"]
    assert result["answer"] == literal
