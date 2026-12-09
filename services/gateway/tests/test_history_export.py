"""history-data-controls D7–D9：匯出格式、遮罩版內容規則、確認旗標與 fail-closed（合成資料）。"""

import json

import pytest
from data_controls_helpers import (
    EMAIL,
    LOCAL,
    NATIONAL_ID,
    PHONE,
    SECRET_WORD,
    T0,
    Highlight,
    Mark,
    Span,
    app_client,
    at,
    new_store,
    put,
    turn,
)

MASKED = {"mode": "masked"}
SECRETS = (NATIONAL_ID, PHONE, EMAIL, SECRET_WORD, "合成回答", "合成思考")


def export(client, body=MASKED):
    response = client.post("/v1/conversations/export", json=body)
    assert response.status_code == 200, response.text
    return response


def span(message, text, kind="TW_NATIONAL_ID"):
    start = message.index(text)
    return Span(start=start, end=start + len(text), type=kind)


def masked_turns(response):
    return [t for c in response.json()["conversations"] for t in c["turns"]]


def test_masked_never_contains_span_text(tmp_path, monkeypatch):
    store, backend = new_store()
    phone_msg = "我的電話 " + PHONE
    id_msg = "身分證 " + NATIONAL_ID
    email_msg = "信箱 " + EMAIL
    secret_msg = "專案 " + SECRET_WORD
    turns = [
        turn("合成一般問題", at=at(T0), answer="答案含 " + NATIONAL_ID),
        turn(
            phone_msg,
            at=at(T0 + 1),
            level="SENSITIVE",
            route="CLOUD_MASKED",
            reason="MASKED",
            spans=[span(phone_msg, PHONE, "MOBILE_PHONE")],
        ),
        turn(id_msg, at=at(T0 + 2), level="HIGH_RISK", route="LOCAL", reason="MODEL_FLAGGED", target=LOCAL),
        turn(email_msg, at=at(T0 + 3), route="LOCAL", target=LOCAL),
        turn(secret_msg, at=at(T0 + 4), level="HIGH_RISK", route="CLOUD", reason="USER_OVERRIDE"),
        turn("合成失敗 " + EMAIL, at=at(T0 + 5), status="failed"),
        turn("再說一次 " + PHONE, at=at(T0 + 6)),
        # 覆寫輪即使等級不是 HIGH_RISK 也一律不輸出（原文照送已出境，但匯出不替使用者再帶出一次）。
        turn("覆寫 " + SECRET_WORD, at=at(T0 + 7), level="SENSITIVE", route="CLOUD", reason="USER_OVERRIDE"),
    ]
    put(store, backend, turns, created=T0)
    client, calls = app_client(store, tmp_path, monkeypatch)
    response = export(client)
    text = response.text
    for secret in SECRETS:
        assert secret not in text
    rows = masked_turns(response)
    assert [r["withheld"] for r in rows] == [False, True, True, True, True, True, False, True]
    assert rows[0]["message"] == "合成一般問題"
    assert rows[6]["message"] == "再說一次 〔遮罩:MOBILE_PHONE〕"
    assert all("answer" not in r and "thinking" not in r for r in rows)
    assert all(r["message"] is None for r in rows if r["withheld"])
    assert rows[2]["level"] == "HIGH_RISK" and rows[2]["route"] == "LOCAL"
    assert rows[4]["reason_code"] == "USER_OVERRIDE"
    assert calls == []


def test_masked_cross_turn_echo(tmp_path, monkeypatch):
    store, backend = new_store()
    first = "我的身分證 " + NATIONAL_ID
    put(
        store,
        backend,
        [
            turn(
                first,
                at=at(T0),
                level="SENSITIVE",
                route="CLOUD_MASKED",
                reason="MASKED",
                spans=[span(first, NATIONAL_ID)],
            ),
            turn("收到嗎", at=at(T0 + 1)),
            turn(
                "剛剛那個號碼再念一次",
                at=at(T0 + 2),
                answer="您的號碼是 " + NATIONAL_ID,
                level="SENSITIVE",
                route="CLOUD_MASKED",
                reason="MASKED",
            ),
        ],
        created=T0,
    )
    client, _ = app_client(store, tmp_path, monkeypatch)
    assert NATIONAL_ID not in export(client).text


def test_masked_safe_turn_with_masked_history(tmp_path, monkeypatch):
    store, backend = new_store()
    first = "我的身分證 " + NATIONAL_ID
    put(
        store,
        backend,
        [
            turn(
                first,
                at=at(T0),
                level="SENSITIVE",
                route="CLOUD_MASKED",
                reason="MASKED",
                spans=[span(first, NATIONAL_ID)],
            ),
            turn("請確認格式", at=at(T0 + 1), answer="格式正確：" + NATIONAL_ID),
        ],
        created=T0,
    )
    client, _ = app_client(store, tmp_path, monkeypatch)
    response = export(client)
    assert NATIONAL_ID not in response.text
    assert masked_turns(response)[1]["message"] == "請確認格式"


def test_masked_aggregate_only_span(tmp_path, monkeypatch):
    # 整體判定範圍投影到當則後遮罩出境，但不存檔：當則 spans 為空（探針 aggregate_*）。
    store, backend = new_store()
    put(
        store,
        backend,
        [
            turn(
                "專案代號 " + SECRET_WORD + " 下週上線",
                at=at(T0),
                level="SENSITIVE",
                route="CLOUD_MASKED",
                reason="MASKED",
            )
        ],
        created=T0,
    )
    client, _ = app_client(store, tmp_path, monkeypatch)
    response = export(client)
    assert SECRET_WORD not in response.text
    assert masked_turns(response)[0]["withheld"] is True


def test_masked_union_includes_marks_highlights_and_revised_marks(tmp_path, monkeypatch):
    store, backend = new_store()
    a = "代號 " + SECRET_WORD
    b = "信箱 " + EMAIL
    c = "電話 " + PHONE
    marked = turn(a, at=at(T0), marks=[Mark(start=3, end=5, action="ALLOW")])
    lit = turn(
        b, at=at(T0 + 1), highlights=[Highlight(start=3, end=3 + len(EMAIL), kind="MASK", source="MASK_LIST")]
    )
    revised = turn(c, at=at(T0 + 2))
    revised.revised_marks = [Mark(start=3, end=3 + len(PHONE), action="MASK")]
    echo = turn(" ".join([SECRET_WORD, EMAIL, PHONE]), at=at(T0 + 3))
    put(store, backend, [marked, lit, revised, echo], created=T0)
    client, _ = app_client(store, tmp_path, monkeypatch)
    text = export(client).text
    for secret in (SECRET_WORD, EMAIL, PHONE):
        assert secret not in text


def test_masked_titles(tmp_path, monkeypatch):
    store, backend = new_store()
    put(store, backend, [], created=T0, title="新對話 3")
    put(store, backend, [], created=T0 + 1, title="合成客戶名稱")
    client, _ = app_client(store, tmp_path, monkeypatch)
    titles = sorted(c["title"] for c in export(client).json()["conversations"])
    assert titles == ["〔已略標題〕", "新對話 3"]


def test_export_headers_and_format(tmp_path, monkeypatch):
    store, backend = new_store()
    put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    client, _ = app_client(store, tmp_path, monkeypatch)
    response = export(client)
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-type"].startswith("application/json")
    disposition = response.headers["content-disposition"]
    assert disposition.startswith('attachment; filename="hybrid-agent-history-') and disposition.endswith(
        '-masked.json"'
    )
    body = response.json()
    assert (
        body["format"] == "hybrid_agent.history-export" and body["version"] == 1 and body["mode"] == "masked"
    )


LAX_TRUE = ["yes", 1, "1", "on", "true"]


@pytest.mark.parametrize(
    "body",
    [{"mode": "original"}, {"mode": "original", "confirm_plaintext": False}]
    + [{"mode": "original", "confirm_plaintext": value} for value in LAX_TRUE],
)
def test_original_requires_confirmation(tmp_path, monkeypatch, body):
    store, backend = new_store()
    put(store, backend, [turn("身分證 " + NATIONAL_ID, at=at(T0))], created=T0)
    client, _ = app_client(store, tmp_path, monkeypatch)
    response = client.post("/v1/conversations/export", json=body)
    assert response.status_code == 422
    assert response.json() == {"code": "HISTORY_CONFIRMATION_REQUIRED"}
    assert NATIONAL_ID not in response.text


def test_original_contains_everything_but_reservation(tmp_path, monkeypatch):
    store, backend = new_store()
    put(store, backend, [turn("身分證 " + NATIONAL_ID, at=at(T0), route="LOCAL", target=LOCAL)], created=T0)
    client, _ = app_client(store, tmp_path, monkeypatch)
    response = export(client, {"mode": "original", "confirm_plaintext": True})
    assert response.headers["content-disposition"].endswith('-original.json"')
    data = response.json()
    t = data["conversations"][0]["turns"][0]
    assert t["message"].endswith(NATIONAL_ID) and t["result"]["thinking"] == "合成思考"
    assert "reservation" not in json.dumps(data)


def test_partial_corruption_yields_no_file(tmp_path, monkeypatch):
    store, backend = new_store()
    put(store, backend, [turn("合成問題", at=at(T0))], created=T0)
    backend.values[store.key("00000000-0000-4000-8000-000000000000")] = b"synthetic-corrupt"
    client, _ = app_client(store, tmp_path, monkeypatch)
    for body in (MASKED, {"mode": "original", "confirm_plaintext": True}):
        response = client.post("/v1/conversations/export", json=body)
        assert response.status_code == 503
        assert response.json() == {"code": "HISTORY_CORRUPT"}
        assert "content-disposition" not in response.headers


def test_export_rejects_unknown_fields(tmp_path, monkeypatch):
    store, _ = new_store()
    client, _ = app_client(store, tmp_path, monkeypatch)
    assert client.post("/v1/conversations/export", json={"mode": "masked", "path": "x"}).status_code == 422
    assert client.post("/v1/conversations/export", json={"mode": "plain"}).status_code == 422


def contract_validator():
    from pathlib import Path

    import yaml
    from jsonschema import Draft202012Validator
    from referencing import Registry, Resource
    from referencing.jsonschema import DRAFT202012

    doc = yaml.safe_load(
        (Path(__file__).resolve().parents[3] / "contracts/openapi.yaml").read_text(encoding="utf-8")
    )
    registry = Registry().with_resource(
        "urn:api", Resource.from_contents(doc, default_specification=DRAFT202012)
    )

    def validate(name, value):
        Draft202012Validator({"$ref": f"urn:api#/components/schemas/{name}"}, registry=registry).validate(
            value
        )

    return validate


def test_responses_match_contract(tmp_path, monkeypatch):
    validate = contract_validator()
    store, backend = new_store()
    msg = "身分證 " + NATIONAL_ID
    put(
        store,
        backend,
        [
            turn("合成問題", at=at(T0)),
            turn(
                msg,
                at=at(T0 + 1),
                level="SENSITIVE",
                route="CLOUD_MASKED",
                reason="MASKED",
                spans=[span(msg, NATIONAL_ID)],
            ),
            turn("合成處理失敗", at=at(T0 + 2), status="failed"),
        ],
        created=T0,
    )
    client, _ = app_client(store, tmp_path, monkeypatch)
    validate("HistoryExport", export(client).json())
    validate("HistoryExport", export(client, {"mode": "original", "confirm_plaintext": True}).json())
    validate("RetentionSettings", client.get("/v1/conversations/retention").json())
    validate(
        "RetentionSettings",
        client.put(
            "/v1/conversations/retention",
            json={"retention_days": 365, "expected_revision": 0, "acknowledge_deletion": True},
        ).json(),
    )
    refused = client.post("/v1/conversations/purge", json={})
    validate("ErrorBody", refused.json())
    validate(
        "PurgeResult",
        client.post("/v1/conversations/purge", json={"confirmation": "DELETE_ALL_CONVERSATIONS"}).json(),
    )
    masked = export(client).json()
    masked["conversations"] = [{"id": "x"}]
    from jsonschema import ValidationError

    with pytest.raises(ValidationError):
        validate("HistoryExport", masked)
