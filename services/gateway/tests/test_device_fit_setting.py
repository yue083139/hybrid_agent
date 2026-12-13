"""device-fit-classifier D6 驗收：GET／PUT /v1/device-fit 讀寫顯卡預算比例（M-177）。

全部合成資料；比例只影響下次 make dev 的推薦，不得影響判定與路由。
"""

import json

import pytest
from test_risk_action_setting import CLOUD, FLAG, JSON, ORIGIN, Stack, chat_route

FILE = "device-fit.json"


@pytest.fixture
def stack(tmp_path, monkeypatch):
    return Stack(tmp_path, monkeypatch)


def write(stack, raw: bytes):
    stack.folder.mkdir(parents=True, exist_ok=True)
    (stack.folder / FILE).write_bytes(raw)


def saved(value):
    return json.dumps({"version": 1, "value": value}).encode()


def current(client):
    r = client.get("/v1/device-fit", headers=ORIGIN)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    return r.json()


def put(client, body, headers=JSON):
    return client.put("/v1/device-fit", json=body, headers=headers)


def test_default_without_file(stack):
    with stack.client() as c:
        assert current(c) == {"vram_budget_ratio": 0.4, "source": "DEFAULT"}


def test_write_survives_restart(stack):
    with stack.client() as c:
        r = put(c, {"vram_budget_ratio": 0.6})
        assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
        assert r.json() == {"vram_budget_ratio": 0.6, "source": "RUNTIME"}
    assert json.loads((stack.folder / FILE).read_bytes()) == {"version": 1, "value": 0.6}
    with stack.client() as c:
        assert current(c) == {"vram_budget_ratio": 0.6, "source": "RUNTIME"}


@pytest.mark.parametrize("value", [0.1, 0.45, 0.9])
def test_accepts_bounds_and_steps(stack, value):
    with stack.client() as c:
        expected = {"vram_budget_ratio": value, "source": "RUNTIME"}
        assert put(c, {"vram_budget_ratio": value}).json() == expected


@pytest.mark.parametrize(
    "body",
    [
        {"vram_budget_ratio": 0.95},
        {"vram_budget_ratio": 0.33},
        {"vram_budget_ratio": 0.05},
        {"vram_budget_ratio": "0.5"},
        {"vram_budget_ratio": True},
        {"vram_budget_ratio": None},
        {},
        {"vram_budget_ratio": 0.5, "secret_key_name": 1},
    ],
)
def test_invalid_body_422_file_unchanged(stack, body):
    write(stack, saved(0.6))
    with stack.client() as c:
        r = put(c, body)
        assert r.status_code == 422
        assert "secret_key_name" not in r.text and "0.95" not in r.text and "0.33" not in r.text
        assert current(c) == {"vram_budget_ratio": 0.6, "source": "RUNTIME"}
    assert (stack.folder / FILE).read_bytes() == saved(0.6)


CORRUPT = {
    "非 JSON": b"{",
    "非 UTF-8": b"\xff\xfe\x00",
    "越界": saved(0.95),
    "非倍數": saved(0.33),
    "布林": saved(True),
    "版本": json.dumps({"version": 2, "value": 0.5}).encode(),
    "多鍵": json.dumps({"version": 1, "value": 0.5, "x": 1}).encode(),
    "過大": b" " * 2048 + saved(0.5),
    "無限大": b'{"version": 1, "value": Infinity}',
    "NaN": b'{"version": 1, "value": NaN}',
    "溢位": b'{"version": 1, "value": 1e308}',
}


@pytest.mark.parametrize("case", list(CORRUPT))
def test_corrupt_file_falls_back(stack, case):
    write(stack, CORRUPT[case])
    with stack.client() as c:
        assert current(c) == {"vram_budget_ratio": 0.4, "source": "FALLBACK"}
        assert put(c, {"vram_budget_ratio": 0.5}).json() == {"vram_budget_ratio": 0.5, "source": "RUNTIME"}


@pytest.mark.parametrize("fault", ["replace", "storage_unavailable"])
def test_write_failure_503_keeps_value(stack, monkeypatch, fault):
    from hybrid_gateway import device_fit_setting

    with stack.client() as c:
        assert put(c, {"vram_budget_ratio": 0.6}).status_code == 200
        if fault == "replace":

            def broken(*args, **kwargs):
                raise OSError("合成：C:/Users/合成/不准記錄")

            monkeypatch.setattr(device_fit_setting.os, "replace", broken)
        else:
            # 模擬另一程序持鎖：lifespan 此時同時拿不到設定組（storage-isolation D1）。
            c.app.state.settings_available = False
        r = put(c, {"vram_budget_ratio": 0.8})
        assert (r.status_code, r.json()) == (503, {"code": "SETTINGS_UNAVAILABLE"})
        assert current(c) == {"vram_budget_ratio": 0.6, "source": "RUNTIME"}
    assert (stack.folder / FILE).read_bytes() == saved(0.6)
    assert sorted(p.name for p in stack.folder.iterdir()) == [FILE]


@pytest.mark.parametrize(
    "case",
    ["外來 Host", "外來 Origin", "非迴路", "text/plain", "缺 Content-Type", "兩個 Content-Type"],
)
def test_put_rejects_foreign_and_non_json(stack, case):
    body = b'{"vram_budget_ratio":0.6}'
    headers = {
        "外來 Host": [("host", "evil.example:8000"), ("content-type", "application/json")],
        "外來 Origin": [("origin", "http://evil.example"), ("content-type", "application/json")],
        "非迴路": [("content-type", "application/json")],
        "text/plain": [*ORIGIN.items(), ("content-type", "text/plain")],
        "缺 Content-Type": list(ORIGIN.items()),
        "兩個 Content-Type": [
            *ORIGIN.items(),
            ("content-type", "application/json"),
            ("content-type", "application/json"),
        ],
    }[case]
    address = ("192.0.2.10", 1) if case == "非迴路" else ("127.0.0.1", 1)
    with stack.client(address=address) as c:
        r = c.request("PUT", "/v1/device-fit", content=body, headers=headers)
    assert r.status_code in {403, 415}
    assert not (stack.folder / FILE).exists()


def test_get_rejects_foreign_origin(stack):
    with stack.client() as c:
        r = c.get("/v1/device-fit", headers={"Origin": "http://evil.example"})
    assert r.status_code == 403


@pytest.mark.parametrize("ratio", [0.1, 0.9])
def test_ratio_never_changes_routing(stack, ratio):
    """比例不屬安全設定：寫入任何值，判定與路由都不變，雲端 0 次。"""
    with stack.client() as c:
        before = chat_route(c, CLOUD)
        assert put(c, {"vram_budget_ratio": ratio}).status_code == 200
        assert chat_route(c, CLOUD) == before
        r = c.post("/v1/classify", json={"text": FLAG}, headers=ORIGIN)
        assert r.json()["level"] == "HIGH_RISK"
    assert stack.sent == []


def test_log_has_no_path_or_content(stack, caplog):
    write(stack, b"{")
    with caplog.at_level("INFO"), stack.client() as c:
        current(c)
        put(c, {"vram_budget_ratio": 0.5})
    lines = [r.getMessage() for r in caplog.records if "device_fit" in r.getMessage()]
    assert lines
    for line in lines:
        assert str(stack.data_dir) not in line and "{" not in line


NON_FINITE = [
    b'{"vram_budget_ratio": Infinity}',
    b'{"vram_budget_ratio": -Infinity}',
    b'{"vram_budget_ratio": NaN}',
    b'{"vram_budget_ratio": 1e308}',
]


@pytest.mark.parametrize("raw", NON_FINITE)
def test_non_finite_ratio_422_file_unchanged(stack, raw):
    """實作輪紅隊 m1：非有限值與極大值須回 422，不得拋 OverflowError 成 500。"""
    with stack.client() as c:
        assert put(c, {"vram_budget_ratio": 0.6}).status_code == 200
        r = c.put("/v1/device-fit", content=raw, headers=JSON)
        assert r.status_code == 422
        assert current(c) == {"vram_budget_ratio": 0.6, "source": "RUNTIME"}
    assert (stack.folder / FILE).read_bytes() == saved(0.6)
