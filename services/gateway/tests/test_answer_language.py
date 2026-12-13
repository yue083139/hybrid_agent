"""偏好回答語言（answer-language D1～D10）：設定讀寫、出境咽喉附帶固定句、fail-closed 與日誌。

只用合成文字與假金鑰；雲端一律以假轉接器替換，本機 Ollama 以 MockTransport 替換。
"""

import ast
import asyncio
import importlib.util
import json
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest
from instructions_helpers import LOCAL, NO_SYSTEM, ORIGIN, FakeOllama, build, put_instructions
from pydantic import SecretStr
from test_custom_instructions_egress import (
    CODE_WORD,
    RISKY_MESSAGE,
    SAFE_MESSAGE,
    SAFE_TEXT,
    SECRET_PROJECT,
    chat,
    send,
)

from hybrid_gateway import answer_language, egress
from hybrid_gateway import app as app_module
from hybrid_gateway.answer_language import FILE_NAME, AnswerLanguageSetting
from hybrid_gateway.master_key import VaultUnavailable

JSON = {**ORIGIN, "Content-Type": "application/json"}
LANGUAGES = ("NONE", "ZH_HANT", "ZH_HANS", "EN")
SPOKEN = ("ZH_HANT", "ZH_HANS", "EN")
ZH_HANT_LINE = "所有問題請以繁體中文回答，除了專業術語、名詞可使用原文。"
EN_LINE = "Answer all questions in English. Technical terms and proper nouns may keep their original form."
ROOT = Path(__file__).resolve().parents[3]


def folder(tmp_path):
    return tmp_path / "settings"


def saved(value):
    return json.dumps({"version": 1, "value": value}).encode()


def current(client):
    response = client.get("/v1/answer-language", headers=ORIGIN)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def put_language(client, value, headers=JSON):
    return client.put("/v1/answer-language", content=json.dumps({"language": value}), headers=headers)


def set_language(client, value):
    response = put_language(client, value)
    assert response.status_code == 200, response.text
    return response.json()


def all_lines():
    return [line for line in egress.LANGUAGE_LINES.values() if line]


# ── M-216：設定讀寫 ──


def test_default_is_none_when_never_set(tmp_path, monkeypatch):
    client, _, _, _ = build(tmp_path, monkeypatch)
    with client:
        assert current(client) == {"language": "NONE", "source": "DEFAULT"}
    assert not (folder(tmp_path) / FILE_NAME).exists()


def test_before_lifespan_is_fallback_none():
    setting = AnswerLanguageSetting()
    assert setting.current() == "NONE" and setting.snapshot() == ("NONE", "FALLBACK")


@pytest.mark.parametrize("value", LANGUAGES)
def test_put_persists_across_restart(tmp_path, monkeypatch, value):
    client, _, _, _ = build(tmp_path, monkeypatch)
    with client:
        assert set_language(client, value) == {"language": value, "source": "RUNTIME"}
        assert current(client) == {"language": value, "source": "RUNTIME"}
    assert (folder(tmp_path) / FILE_NAME).read_bytes() == saved(value)
    again, _, _, _ = build(tmp_path, monkeypatch, vault=False)
    with again:
        assert current(again) == {"language": value, "source": "RUNTIME"}


CORRUPT = {
    "非 JSON": b"{",
    "非 UTF-8": b"\xff\xfe\x00",
    "值列舉外": saved("FR"),
    "小寫": saved("en"),
    "多一鍵": json.dumps({"version": 1, "value": "EN", "x": 1}).encode(),
    "版本 2": json.dumps({"version": 2, "value": "EN"}).encode(),
    "陣列": b'["EN"]',
    "超過 1 KiB": saved("EN") + b" " * 1024,
}


@pytest.mark.parametrize("case", list(CORRUPT))
def test_corrupt_file_falls_back_to_none(tmp_path, monkeypatch, case, caplog):
    caplog.set_level(logging.DEBUG)
    folder(tmp_path).mkdir(parents=True, exist_ok=True)
    (folder(tmp_path) / FILE_NAME).write_bytes(CORRUPT[case])
    client, fake, cloud, _ = build(tmp_path, monkeypatch)
    with client:
        assert current(client) == {"language": "NONE", "source": "FALLBACK"}
        chat(client, SAFE_MESSAGE)
    assert cloud.calls[0]["system"] is None
    assert "setting=answer_language fallback=NONE reason=INVALID" in caplog.text


def test_storage_unavailable_at_startup_is_fallback_and_put_503(tmp_path, monkeypatch):
    folder(tmp_path).mkdir(parents=True, exist_ok=True)
    (folder(tmp_path) / FILE_NAME).write_bytes(saved("EN"))
    real = app_module.secure_directory

    def unavailable(path, *args, **kwargs):
        if path == tmp_path:
            raise VaultUnavailable()
        return real(path, *args, **kwargs)

    monkeypatch.setattr(app_module, "secure_directory", unavailable)
    client, _, _, _ = build(tmp_path, monkeypatch, vault=False)
    with client:
        assert current(client) == {"language": "NONE", "source": "FALLBACK"}
        r = put_language(client, "ZH_HANT")
        assert (r.status_code, r.json()) == (503, {"code": "SETTINGS_UNAVAILABLE"})
        assert current(client) == {"language": "NONE", "source": "FALLBACK"}
    assert (folder(tmp_path) / FILE_NAME).read_bytes() == saved("EN")


@pytest.mark.parametrize("fault", ["replace", "storage_unavailable"])
def test_write_failure_keeps_old_value(tmp_path, monkeypatch, fault):
    client, _, cloud, _ = build(tmp_path, monkeypatch)
    with client:
        set_language(client, "EN")
        if fault == "replace":

            def broken(*args, **kwargs):
                raise OSError("合成：C:/Users/合成/不准記錄")

            monkeypatch.setattr(answer_language.os, "replace", broken)
        else:
            client.app.state.settings_available = False
        r = put_language(client, "ZH_HANT")
        assert (r.status_code, r.json()) == (503, {"code": "SETTINGS_UNAVAILABLE"})
        assert current(client) == {"language": "EN", "source": "RUNTIME"}
        chat(client, SAFE_MESSAGE)
    assert cloud.calls[0]["system"] == EN_LINE
    assert sorted(p.name for p in folder(tmp_path).iterdir() if p.name.startswith((".answer", "answer"))) == [
        FILE_NAME
    ]


@pytest.mark.parametrize(
    "body", [{}, {"language": "FR-合成秘密"}, {"language": "EN", "secret_key_name": 1}, {"language": None}]
)
def test_put_body_validation_does_not_echo(tmp_path, monkeypatch, body):
    client, _, _, _ = build(tmp_path, monkeypatch)
    with client:
        r = client.put("/v1/answer-language", content=json.dumps(body), headers=JSON)
        assert r.status_code == 422
        assert "合成秘密" not in r.text and "secret_key_name" not in r.text
        assert current(client) == {"language": "NONE", "source": "DEFAULT"}
    assert not (folder(tmp_path) / FILE_NAME).exists()


@pytest.mark.parametrize(
    "headers, status",
    [
        ({**ORIGIN, "Content-Type": "text/plain"}, 415),
        ({**ORIGIN, "Content-Type": "application/x-www-form-urlencoded"}, 415),
        ({"Origin": "http://evil.example", "Content-Type": "application/json"}, 403),
    ],
)
def test_put_rejects_foreign_and_non_json(tmp_path, monkeypatch, headers, status):
    client, _, _, _ = build(tmp_path, monkeypatch)
    with client:
        assert put_language(client, "EN", headers=headers).status_code == status
        assert current(client)["language"] == "NONE"


def test_get_rejects_foreign_origin(tmp_path, monkeypatch):
    client, _, _, _ = build(tmp_path, monkeypatch)
    with client:
        assert client.get("/v1/answer-language", headers={"Origin": "http://evil.example"}).status_code == 403


def test_settings_log_has_enum_only(tmp_path, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    client, _, _, _ = build(tmp_path, monkeypatch)
    with client:
        set_language(client, "ZH_HANT")
        chat(client, SAFE_MESSAGE)
    assert "setting=answer_language old=NONE new=ZH_HANT source=RUNTIME" in caplog.text
    assert all(line not in caplog.text for line in all_lines())
    assert str(tmp_path) not in caplog.text


# ── M-217：出境咽喉附帶固定句 ──


def test_constants():
    probe_path = ROOT / "probes" / "answer_language_probe.py"
    spec = importlib.util.spec_from_file_location("answer_language_probe", probe_path)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    assert egress.LANGUAGE_LINES == {
        "NONE": None,
        "ZH_HANT": ZH_HANT_LINE,
        "ZH_HANS": probe.LINES["ZH_HANS"],
        "EN": EN_LINE,
    }
    assert probe.LINES["ZH_HANT"] == ZH_HANT_LINE and probe.LINES["EN"] == EN_LINE


@pytest.mark.parametrize("provider", ["openai", "gemini", "anthropic"])
@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_cloud_system_starts_with_language_line(tmp_path, monkeypatch, provider, path):
    client, _, cloud, store = build(tmp_path, monkeypatch)
    store.put("gemini", SecretStr("0" * 24))
    store.put("anthropic", SecretStr("sk-ant-" + "0" * 24))
    target = {"provider": provider, "model": "m"}
    with client:
        set_language(client, "EN")
        alone = send(client, path, SAFE_MESSAGE, target=target)
        put_instructions(client, SAFE_TEXT)
        both = send(client, path, SAFE_MESSAGE, target=target)
    assert [c["provider"] for c in cloud.calls] == [provider, provider]
    assert cloud.calls[0]["system"] == EN_LINE and alone["instructions_status"] == "NONE"
    assert cloud.calls[1]["system"] == EN_LINE + "\n\n" + SAFE_TEXT
    assert both["instructions_status"] == "APPLIED"
    assert all(EN_LINE not in c["message"] for c in cloud.calls)


@pytest.mark.parametrize("value", SPOKEN)
@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_local_system_is_language_line(tmp_path, monkeypatch, value, path):
    client, fake, cloud, _ = build(tmp_path, monkeypatch)
    with client:
        set_language(client, value)
        result = send(client, path, SAFE_MESSAGE, target=LOCAL)
    body = fake.local_bodies()[-1]
    assert body["messages"][0] == {"role": "system", "content": egress.LANGUAGE_LINES[value]}
    assert result["route"] == "LOCAL" and cloud.calls == []


@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_none_without_instruction_sends_no_system(tmp_path, monkeypatch, path):
    client, fake, cloud, _ = build(tmp_path, monkeypatch)
    with client:
        set_language(client, "EN")
        set_language(client, "NONE")
        send(client, path, SAFE_MESSAGE)
        local = send(client, path, SAFE_MESSAGE, target=LOCAL)
    assert set(cloud.calls[0]) == {"provider", "model", "message", "system", "web_search", "reasoning_effort"}
    assert cloud.calls[0]["system"] is None
    assert all(m["role"] != "system" for m in fake.local_bodies()[-1]["messages"])
    assert local["answer"].endswith(NO_SYSTEM)


def test_dispatch_rejects_value_outside_enum(monkeypatch):
    sent = []
    monkeypatch.setattr(egress, "require_enabled", lambda controls, provider: None)
    monkeypatch.setattr(egress, "call_provider", lambda *a, **k: sent.append(a))
    target = SimpleNamespace(provider="openai")
    with pytest.raises(ValueError):
        asyncio.run(egress.dispatch(None, "合成", target, None, controls=None, language="FR"))
    assert sent == []


def system_sources(source):
    """dispatch 內每個 system 賦值的右式所用名稱；只准語言句與指示文字。"""
    tree = ast.parse(source)
    dispatch = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == "dispatch")
    found = set()
    for node in ast.walk(dispatch):
        targets = [t.id for t in getattr(node, "targets", []) if isinstance(t, ast.Name)]
        if isinstance(node, ast.Assign) and "system" in targets:
            for name in ast.walk(node.value):
                if isinstance(name, ast.Name):
                    found.add(name.id)
                elif isinstance(name, ast.Attribute):
                    value = name.value
                    owner = "const" if isinstance(value, ast.Constant) else getattr(value, "id", "?")
                    found.add(f"{owner}.{name.attr}")
    return found


ALLOWED_SYSTEM_SOURCES = {"line", "instructions", "instructions.text", "part", "const.join"}


def test_system_built_only_from_table_and_attachment():
    source = (ROOT / "services/gateway/src/hybrid_gateway/egress.py").read_text(encoding="utf-8")
    assert "line = LANGUAGE_LINES[language]" in source
    assert system_sources(source) <= ALLOWED_SYSTEM_SOURCES
    for old, new in [
        ("(line, instructions.text)", "(line, instructions.text, original)"),
        ("(line, instructions.text)", "(line, decision.masked)"),
    ]:
        assert old in source
        assert not system_sources(source.replace(old, new)) <= ALLOWED_SYSTEM_SOURCES


# ── M-218：fail-closed、判定隔離、日誌 ──


def set_action(client, value):
    r = client.patch("/v1/settings", content=json.dumps({"high_risk_action": value}), headers=JSON)
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_judge_failure_block_zero_egress(tmp_path, monkeypatch, path):
    fake = FakeOllama()
    client, _, cloud, _ = build(tmp_path, monkeypatch, fake=fake)
    with client:
        set_language(client, "EN")
        set_action(client, "BLOCK")
        fake.down = True
        result = send(client, path, SAFE_MESSAGE)
    assert result["level"] == "HIGH_RISK" and result["route"] == "BLOCK"
    assert cloud.calls == [] and fake.local_bodies() == []


@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_judge_failure_local_answers_with_language_line(tmp_path, monkeypatch, path):
    fake = FakeOllama()
    client, _, cloud, _ = build(tmp_path, monkeypatch, fake=fake)
    with client:
        set_language(client, "ZH_HANT")
        set_action(client, "LOCAL")
        fake.down = True
        result = send(client, path, SAFE_MESSAGE)
    assert result["route"] == "LOCAL" and cloud.calls == []
    assert fake.local_bodies()[-1]["messages"][0] == {"role": "system", "content": ZH_HANT_LINE}


def test_classification_requests_never_carry_language_line(tmp_path, monkeypatch):
    fake = FakeOllama()
    client, _, _, _ = build(tmp_path, monkeypatch, fake=fake)
    with client:
        for value in SPOKEN:
            set_language(client, value)
            put_instructions(client, SAFE_TEXT)
            send(client, "chat", SAFE_MESSAGE)
            send(client, "conversation", RISKY_MESSAGE)
    judged = json.dumps([b for b in fake.calls if "format" in b], ensure_ascii=False)
    assert judged.count(SAFE_TEXT) > 0
    assert all(line not in judged for line in all_lines())


@pytest.mark.parametrize("path", ["chat", "conversation"])
def test_withheld_instruction_keeps_language_line_only(tmp_path, monkeypatch, path):
    client, fake, cloud, _ = build(tmp_path, monkeypatch)
    with client:
        set_language(client, "ZH_HANT")
        put_instructions(client, SECRET_PROJECT)
        cloud_result = send(client, path, SAFE_MESSAGE)
        local_result = send(client, path, SAFE_MESSAGE, target=LOCAL)
    assert cloud_result["instructions_status"] == "WITHHELD" and cloud.calls[0]["system"] == ZH_HANT_LINE
    assert CODE_WORD not in cloud.serialized()
    assert local_result["instructions_status"] == "WITHHELD"
    assert fake.local_bodies()[-1]["messages"][0] == {"role": "system", "content": ZH_HANT_LINE}
    assert CODE_WORD not in json.dumps(fake.local_bodies()[-1], ensure_ascii=False)


def test_masked_message_with_language_line_restores(tmp_path, monkeypatch):
    client, _, cloud, _ = build(tmp_path, monkeypatch)
    cloud.reply_with = lambda call: call["message"]
    with client:
        set_language(client, "EN")
        result = chat(client, "請寫信給 bob@example.com")
    assert result["route"] == "CLOUD_MASKED" and cloud.calls[0]["system"] == EN_LINE
    assert "bob@example.com" not in cloud.serialized() and "bob@example.com" in result["answer"]


def test_request_log_has_no_language_line(tmp_path, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    client, _, _, _ = build(tmp_path, monkeypatch)
    with client:
        for value in SPOKEN:
            set_language(client, value)
            send(client, "chat", SAFE_MESSAGE)
            send(client, "conversation", SAFE_MESSAGE, target=LOCAL)
    assert all(line not in caplog.text for line in all_lines())
