"""storage-isolation 驗收：啟動時三組資料各自失敗，不互相拖垮。

組一「資料根」＝生命週期鎖＋資料根目錄；組二「設定」＝設定目錄；組三「金鑰與會話」＝
金鑰庫目錄、備份目錄、遷移未完成標記。組一失敗三組皆停；組二、組三互不影響。
全部合成資料；假金鑰為 sk- 後接全 0。雲端轉接器一律以計數替身取代。
"""

from uuid import uuid4

import pytest
from test_risk_action_setting import (
    CLOUD,
    FLAG,
    JSON,
    ORIGIN,
    SETTING,
    Stack,
    chat_route,
    controls_refused,
    current,
    patch,
    saved,
)

from hybrid_gateway import app as app_module
from hybrid_gateway.master_key import VaultUnavailable
from hybrid_gateway.storage_lock import LifecycleLock


@pytest.fixture
def stack(tmp_path, monkeypatch):
    return Stack(tmp_path, monkeypatch)


def fail_directory(stack, monkeypatch, pick):
    real = app_module.secure_directory

    def checked(path, *args, **kwargs):
        if pick(path):
            raise VaultUnavailable()
        return real(path, *args, **kwargs)

    monkeypatch.setattr(app_module, "secure_directory", checked)


def break_group(case, stack, monkeypatch):
    if case == "遷移未完成標記":
        stack.data_dir.mkdir(parents=True, exist_ok=True)
        (stack.data_dir / "vault.db.migration-incomplete").write_bytes(b"{}")
    elif case == "備份目錄不可用":
        fail_directory(stack, monkeypatch, lambda p: p.name == "history-backups")
    elif case == "設定目錄不可用":
        fail_directory(stack, monkeypatch, lambda p: p == stack.folder)
    elif case == "生命週期鎖被占":

        def held(self):
            raise VaultUnavailable()

        monkeypatch.setattr(LifecycleLock, "acquire", held)
    else:
        raise AssertionError(case)


def conversations_status(client):
    return client.post("/v1/conversations", json={"target": CLOUD}, headers=ORIGIN).status_code


def keys_status(client):
    return client.get("/v1/keys", headers=ORIGIN).status_code


CONTROLS = {"web_search": False, "providers": {"openai": True, "gemini": True, "anthropic": True}}


def other_writers(client):
    """設定組的其他寫入端點；與 PATCH /v1/settings 同一個可寫旗標（answer-language 加入回答語言）。"""
    return (
        client.put("/v1/provider-controls", json=CONTROLS, headers=JSON).status_code,
        client.put("/v1/device-fit", json={"vram_budget_ratio": 0.7}, headers=JSON).status_code,
        client.put("/v1/answer-language", json={"language": "EN"}, headers=JSON).status_code,
    )


# D1：金鑰與會話組失敗不再拖垮設定


@pytest.mark.parametrize("case", ["遷移未完成標記", "備份目錄不可用"])
def test_vault_group_failure_keeps_saved_settings(stack, monkeypatch, case):
    stack.write(saved("LOCAL"))
    break_group(case, stack, monkeypatch)
    with stack.client() as c:
        # 修正前：設定被連帶判成資料根不可用 ⇒ BLOCK／FALLBACK。
        assert current(c) == ("LOCAL", "RUNTIME")
        # 金鑰庫與會話仍停（既有停寫行為不變）。
        assert keys_status(c) == 503
        assert conversations_status(c) >= 400
        # 設定仍可寫：設定檔不屬金鑰庫遷移的範圍。
        assert patch(c, "BLOCK").status_code == 200
        assert current(c) == ("BLOCK", "RUNTIME")
        assert other_writers(c) == (200, 200, 200)
    assert (stack.folder / SETTING).read_bytes() == saved("BLOCK")
    assert stack.sent == []


@pytest.mark.parametrize("case", ["遷移未完成標記", "備份目錄不可用"])
def test_vault_group_failure_still_zero_egress(stack, monkeypatch, case):
    """設定讀回 LOCAL 後雲端目標仍拿不到金鑰；判定器故障時亦零出境。"""
    stack.write(saved("LOCAL"))
    break_group(case, stack, monkeypatch)
    with stack.client() as c:
        safe = c.post("/v1/chat", json={"message": "合成的安全問題", "target": CLOUD}, headers=ORIGIN)
        assert safe.status_code >= 400
        stack.state["classifier_down"] = True
        r = c.post("/v1/chat", json={"message": FLAG, "target": CLOUD}, headers=ORIGIN)
        assert r.status_code >= 400 or r.json()["route"] in {"LOCAL", "BLOCK"}
    assert stack.sent == []


# D2：設定組失敗不再拖垮金鑰與會話


def test_settings_folder_failure_keeps_vault_and_conversations(stack, monkeypatch):
    stack.write(saved("LOCAL"))
    break_group("設定目錄不可用", stack, monkeypatch)
    with stack.client() as c:
        # 設定照舊 fail-closed。
        assert current(c) == ("BLOCK", "FALLBACK")
        r = patch(c, "LOCAL")
        assert (r.status_code, r.json()) == (503, {"code": "SETTINGS_UNAVAILABLE"})
        assert other_writers(c) == (503, 503, 503)
        assert controls_refused(c) == "BLOCK"
        # 修正前：金鑰庫與會話被連帶停用。
        assert keys_status(c) == 200
        assert conversations_status(c) == 201
    assert (stack.folder / SETTING).read_bytes() == saved("LOCAL")
    assert stack.sent == []


def test_settings_folder_failure_conversation_zero_egress(stack, monkeypatch):
    break_group("設定目錄不可用", stack, monkeypatch)
    with stack.client() as c:
        stack.state["classifier_down"] = True
        cid = c.post("/v1/conversations", json={"target": CLOUD}, headers=ORIGIN).json()["id"]
        body = {"request_id": str(uuid4()), "expected_revision": 0, "message": FLAG, "target": CLOUD}
        r = c.post(f"/v1/conversations/{cid}/chat", json=body, headers=ORIGIN)
        assert (r.status_code, r.json()) == (503, {"code": "PROVIDER_CONTROLS_UNAVAILABLE"})
    assert stack.sent == []


# D1 邊界：資料根組失敗時三組皆停（既有行為不變）


def test_lock_held_disables_everything(stack, monkeypatch):
    stack.write(saved("LOCAL"))
    break_group("生命週期鎖被占", stack, monkeypatch)
    with stack.client() as c:
        assert current(c) == ("BLOCK", "FALLBACK")
        assert patch(c, "LOCAL").status_code == 503
        assert other_writers(c) == (503, 503, 503)
        assert keys_status(c) == 503
        assert conversations_status(c) >= 400
        assert controls_refused(c) == "BLOCK"
    assert stack.sent == []


def test_healthy_start_positive(stack):
    """正例：三組皆可用時設定讀回、金鑰與會話可用，證明上面的斷言不是因整體壞掉而成立。"""
    stack.write(saved("LOCAL"))
    with stack.client() as c:
        assert current(c) == ("LOCAL", "RUNTIME")
        assert keys_status(c) == 200
        assert conversations_status(c) == 201
        assert chat_route(c)[0] == "LOCAL"
        assert patch(c, "BLOCK", headers=JSON).status_code == 200


# 評審 m：拒絕面目前靠 update() 的 folder 檢查與例外轉換；直接釘住「沒有呼叫寫檔」，
# 日後若寫檔函式改成遇 None 回退到別的目錄，這裡會紅。


@pytest.fixture
def writes(monkeypatch):
    from hybrid_gateway import answer_language, device_fit_setting, provider_controls, runtime_settings

    calls = []
    for module in (runtime_settings, provider_controls, device_fit_setting, answer_language):
        monkeypatch.setattr(module, "write_atomic", lambda path, value, m=module: calls.append(m.__name__))
    return calls


@pytest.mark.parametrize("case", ["設定目錄不可用", "生命週期鎖被占", "未跑 lifespan"])
def test_refused_writes_never_reach_disk(stack, monkeypatch, writes, case):
    stack.write(saved("BLOCK"))
    if case != "未跑 lifespan":
        break_group(case, stack, monkeypatch)
        client = stack.client()
        client.__enter__()
    else:
        client = stack.client()
    try:
        # 寫入值與已存值不同，「檔案未變」才驗得到東西。
        assert patch(client, "LOCAL").status_code == 503
        assert other_writers(client) == (503, 503, 503)
    finally:
        if case != "未跑 lifespan":
            client.__exit__(None, None, None)
    assert writes == []
    assert (stack.folder / SETTING).read_bytes() == saved("BLOCK")
    assert stack.sent == []


def test_allowed_writes_do_reach_disk(stack, monkeypatch, writes):
    """正例：金鑰會話組失敗時三個寫入真的呼叫寫檔，證明上面的空清單不是替身失效。"""
    break_group("遷移未完成標記", stack, monkeypatch)
    with stack.client() as c:
        assert patch(c, "BLOCK").status_code == 200
        assert other_writers(c) == (200, 200, 200)
    assert sorted(writes) == [
        "hybrid_gateway.answer_language",
        "hybrid_gateway.device_fit_setting",
        "hybrid_gateway.provider_controls",
        "hybrid_gateway.runtime_settings",
    ]
