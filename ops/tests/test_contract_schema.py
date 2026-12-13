"""契約 contracts/openapi.yaml 的永久負例：凍結的約束一旦被放寬即轉紅。

反例來自契約 v0.1 雙通道評審（N10、N13、N14、N16）；合法例確保約束沒有誤殺正常回應。
"""

from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

ROOT = Path(__file__).resolve().parents[2]
DOC = yaml.safe_load((ROOT / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))
REGISTRY = Registry().with_resource("urn:api", Resource.from_contents(DOC, default_specification=DRAFT202012))

KEY = "sk-" + "0" * 30
OK_CHAT = {
    "answer": "hi",
    "level": "SAFE",
    "categories": [],
    "spans": [],
    "highlights": [],
    "reason_code": "CLEAN",
    "route": "CLOUD",
    "requested_provider": "openai",
    "sources": [],
}
SRC = {"url": "https://example.com/a", "title": "合成來源"}


def valid(schema: str, instance: object) -> bool:
    v = Draft202012Validator({"$ref": f"urn:api#/components/schemas/{schema}"}, registry=REGISTRY)
    return v.is_valid(instance)


@pytest.mark.parametrize(
    ("schema", "instance"),
    [
        ("ChatResponse", {**OK_CHAT, "level": "HIGH_RISK", "reason_code": "MODEL_FLAGGED"}),
        ("ChatResponse", {**OK_CHAT, "level": "SENSITIVE", "reason_code": "MASKED"}),
        ("ChatResponse", {**OK_CHAT, "level": "HIGH_RISK", "route": "BLOCK"}),
        ("ChatResponse", {**OK_CHAT, "answer": None}),
        ("ChatResponse", {**OK_CHAT, "requested_provider": "ollama"}),
        ("ChatResponse", {**OK_CHAT, "original_text": "客戶身分證"}),
        ("ChatRequest", {"message": "hi", "target": {"provider": "gemini", "model": "../../v1beta/files?x"}}),
        (
            "ChatRequest",
            {"message": "hi", "history": ["前文"], "target": {"provider": "openai", "model": "m"}},
        ),
        ("KeyWrite", {"api_key": "ab12"}),
        ("KeyWrite", {"api_key": "sk-" + "0" * 20 + " x"}),
        (
            "KeyStatus",
            {"provider": "openai", "configured": True, "last4": "0000", "updated_at": None, "api_key": KEY},
        ),
        ("ErrorBody", {"code": "PROVIDER_ERROR", "message": "upstream said ..."}),
        ("Health", {"status": "ok", "version": "0.1.0", "extra": 1}),
        ("Span", {"start": 0, "end": 3, "type": "EMAIL", "text": "a@b"}),
    ],
    ids=[
        "high-risk-cloud",
        "sensitive-cloud",
        "block-with-answer",
        "cloud-null-answer",
        "ollama-cloud",
        "chat-extra-field",
        "model-path-traversal",
        "chat-history",
        "api-key-short",
        "api-key-space",
        "status-leaks-key",
        "error-upstream-message",
        "health-extra",
        "span-with-text",
    ],
)
def test_contract_rejects(schema, instance):
    assert not valid(schema, instance)


@pytest.mark.parametrize(
    ("schema", "instance"),
    [
        ("ChatResponse", OK_CHAT),
        (
            "ChatResponse",
            {
                **OK_CHAT,
                "level": "HIGH_RISK",
                "route": "BLOCK",
                "answer": None,
                "reason_code": "LOCAL_UNAVAILABLE",
            },
        ),
        (
            "ChatResponse",
            {
                **OK_CHAT,
                "level": "SENSITIVE",
                "route": "CLOUD_MASKED",
                "reason_code": "MASKED",
                "spans": [{"start": 3, "end": 13, "type": "TW_NATIONAL_ID"}],
            },
        ),
        ("ChatRequest", {"message": "hi", "target": {"provider": "ollama", "model": "qwen3:14b"}}),
        ("KeyWrite", {"api_key": KEY}),
        ("ErrorBody", {"code": "KEY_NOT_CONFIGURED"}),
    ],
    ids=["safe-cloud", "block-null", "masked", "ollama-model", "key-ok", "error-code"],
)
def test_contract_accepts(schema, instance):
    assert valid(schema, instance)


@pytest.mark.parametrize("provider", ["openai", "gemini", "anthropic"])
def test_cloud_metadata_contract_accepts_all_cloud_providers(provider):
    assert valid(
        "ProviderModels",
        {
            "provider": provider,
            "models": [
                {
                    "id": "synthetic-model",
                    "tier": "other",
                    "supported_reasoning_efforts": [],
                    "default_reasoning_effort": None,
                }
            ],
        },
    )
    assert valid("ProviderConnection", {"provider": provider, "connected": True})


@pytest.mark.parametrize("provider", ["ollama", "unknown"])
def test_metadata_contract_rejects_noncloud(provider):
    assert not valid("ProviderModels", {"provider": provider, "models": []})
    assert not valid("ProviderConnection", {"provider": provider, "connected": True})


@pytest.mark.parametrize(
    "instance",
    [
        {k: v for k, v in OK_CHAT.items() if k != "sources"},
        {**OK_CHAT, "level": "HIGH_RISK", "route": "BLOCK", "answer": None, "sources": [SRC]},
        {**OK_CHAT, "level": "HIGH_RISK", "route": "LOCAL", "sources": [SRC]},
        {**OK_CHAT, "sources": [SRC] * 21},
        {**OK_CHAT, "sources": [{**SRC, "extra": 1}]},
        {**OK_CHAT, "sources": [{**SRC, "title": ""}]},
        {**OK_CHAT, "sources": [{**SRC, "title": "長" * 301}]},
        {**OK_CHAT, "sources": [{**SRC, "url": "https://example.com/" + "a" * 2048}]},
        *(
            {**OK_CHAT, "sources": [{**SRC, "url": url}]}
            for url in [
                "http://example.com/a",
                "javascript:alert(1)",
                "https:///x",
                "https://?q",
                "https://#x",
                "https://:443/x",
                "https://u@example.com/x",
                "https://example.com/a b",
            ]
        ),
    ],
)
def test_chat_sources_contract_rejects(instance):
    assert not valid("ChatResponse", instance)


@pytest.mark.parametrize(
    "url", ["https://example.com", "https://example.com/a?q=1#f", "https://host:8443/a", "https://host?q=1"]
)
def test_chat_sources_contract_accepts(url):
    assert valid("ChatResponse", {**OK_CHAT, "sources": [{**SRC, "url": url}] * 20})
    assert valid(
        "ChatResponse",
        {
            **OK_CHAT,
            "route": "CLOUD_MASKED",
            "level": "SENSITIVE",
            "reason_code": "MASKED",
            "sources": [{"url": url, "title": "長" * 300}],
        },
    )


HASH = "0" * 64
OVERRIDE = {
    "mode": "MASK_ALL",
    "content_sha256": HASH,
    "acknowledged_reason": "MODEL_FLAGGED",
    "acknowledged_categories": [],
}
TARGET = {"provider": "openai", "model": "m"}


@pytest.mark.parametrize(
    ("schema", "instance"),
    [
        ("ChatResponse", {k: v for k, v in OK_CHAT.items() if k != "highlights"}),
        ("Highlight", {"start": 0, "end": 2, "kind": "BLOCK", "source": "DENY_LIST", "text": "鳳凰"}),
        ("Highlight", {"start": 0, "end": 2, "kind": "RED", "source": "RULE"}),
        ("Mark", {"start": 0, "end": 2, "action": "MASK", "text": "王小明"}),
        ("Mark", {"start": 0, "end": 2, "action": "SEND"}),
        ("ChatRequest", {"message": "hi", "target": TARGET, "override": {**OVERRIDE, "content_sha256": "x"}}),
        ("ChatRequest", {"message": "hi", "target": TARGET, "override": {**OVERRIDE, "note": "原文"}}),
        (
            "ChatRequest",
            {"message": "hi", "target": TARGET, "marks": [{"start": 0, "end": 1, "action": "MASK"}] * 201},
        ),
        ("Rule", {"id": "0" * 32, "list": "allow", "text": "x", "created_at": "2026-12-05T00:00:00Z"}),
        ("RuleCreate", {"list": "allow", "text": "兩行\n文字"}),
        ("RuleCreate", {"list": "regex", "text": "鳳凰計畫"}),
        ("ErrorBody", {"code": "OVERRIDE_STALE", "detail": "類別不符"}),
    ],
    ids=[
        "chat-missing-highlights",
        "highlight-with-text",
        "highlight-bad-kind",
        "mark-with-text",
        "mark-bad-action",
        "override-bad-hash",
        "override-extra-field",
        "too-many-marks",
        "rule-too-short",
        "rule-newline",
        "rule-bad-list",
        "error-with-detail",
    ],
)
def test_block_review_contract_rejects(schema, instance):
    assert not valid(schema, instance)


@pytest.mark.parametrize(
    ("schema", "instance"),
    [
        (
            "ChatResponse",
            {
                **OK_CHAT,
                "level": "SENSITIVE",
                "route": "CLOUD_MASKED",
                "reason_code": "USER_OVERRIDE",
                "categories": ["CONTRACT"],
                "spans": [{"start": 0, "end": 4, "type": "USER_BLOCK"}],
                "highlights": [{"start": 0, "end": 4, "kind": "BLOCK", "source": "DENY_LIST"}],
            },
        ),
        (
            "ChatResponse",
            {
                **OK_CHAT,
                "level": "HIGH_RISK",
                "route": "BLOCK",
                "answer": None,
                "reason_code": "RULES_UNAVAILABLE",
            },
        ),
        (
            "ChatRequest",
            {
                "message": "王小明請假",
                "target": TARGET,
                "marks": [{"start": 0, "end": 3, "action": "MASK"}],
                "override": {**OVERRIDE, "credential_phrase": "我確認送出憑證"},
            },
        ),
        ("RuleCreate", {"list": "deny", "text": "鳳凰計畫"}),
        (
            "RuleList",
            {
                "rules": [
                    {"id": "a" * 32, "list": "mask", "text": "王小明", "created_at": "2026-12-05T00:00:00Z"}
                ]
            },
        ),
        ("ErrorBody", {"code": "RULES_UNAVAILABLE"}),
    ],
    ids=[
        "override-response",
        "rules-unavailable",
        "chat-marks-override",
        "rule-create",
        "rule-list",
        "rules-error",
    ],
)
def test_block_review_contract_accepts(schema, instance):
    assert valid(schema, instance)


@pytest.mark.parametrize(
    ("instance", "ok"),
    [
        ({"code": "OVERRIDE_CONFIRMATION_REQUIRED"}, True),
        ({"detail": [{"loc": ["body", "message"], "type": "missing"}]}, True),
        ({"code": "OVERRIDE_STALE"}, False),
        ({"code": "OVERRIDE_CONFIRMATION_REQUIRED", "message": "合成"}, False),
        ({"code": "OVERRIDE_CONFIRMATION_REQUIRED", "detail": []}, False),
    ],
)
def test_chat_unprocessable_body(instance, ok):
    assert valid("ChatUnprocessableBody", instance) is ok


def test_chat_paths_use_unprocessable_body():
    chat = DOC["paths"]["/v1/chat"]["post"]["responses"]["422"]
    conversation = DOC["paths"]["/v1/conversations/{conversation_id}/chat"]["post"]["responses"]["422"]
    assert chat == {"$ref": "#/components/responses/ChatUnprocessable"}
    assert conversation["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ChatUnprocessableBody"
    }


LOCAL_CHAT = {**OK_CHAT, "route": "LOCAL", "requested_provider": "ollama"}


@pytest.mark.parametrize(
    "instance",
    [
        {**OK_CHAT, "thinking": "合成思考"},
        {
            **OK_CHAT,
            "route": "CLOUD_MASKED",
            "level": "SENSITIVE",
            "reason_code": "MASKED",
            "thinking": "合成思考",
        },
        {**OK_CHAT, "level": "HIGH_RISK", "route": "BLOCK", "answer": None, "thinking": "合成思考"},
        {**LOCAL_CHAT, "thinking": "思" * 32001},
        {**LOCAL_CHAT, "thinking": 123},
    ],
    ids=["cloud-thinking", "masked-thinking", "block-thinking", "too-long", "not-string"],
)
def test_chat_thinking_contract_rejects(instance):
    assert not valid("ChatResponse", instance)


@pytest.mark.parametrize(
    "instance",
    [
        {**LOCAL_CHAT, "thinking": "思" * 32000},
        {**LOCAL_CHAT, "thinking": None},
        LOCAL_CHAT,
        {**OK_CHAT, "thinking": None},
    ],
    ids=["local-max", "local-null", "local-absent", "cloud-null"],
)
def test_chat_thinking_contract_accepts(instance):
    assert valid("ChatResponse", instance)


# settings-risk-action：PATCH /v1/settings 與 high_risk_action_source（contract-delta 第 1～5 項）
SETTINGS_OK = {
    "high_risk_action": "LOCAL",
    "high_risk_action_source": "DEFAULT",
    "classifier_model": "qwen3:4b",
}


@pytest.mark.parametrize(
    ("schema", "instance"),
    [
        ("Settings", SETTINGS_OK),
        ("Settings", {**SETTINGS_OK, "high_risk_action_source": "FALLBACK", "high_risk_action": "BLOCK"}),
        ("SettingsUpdate", {"high_risk_action": "BLOCK"}),
        ("ErrorBody", {"code": "SETTING_LOCKED"}),
        ("ErrorBody", {"code": "SETTINGS_UNAVAILABLE"}),
    ],
)
def test_settings_contract_accepts(schema, instance):
    assert valid(schema, instance)


@pytest.mark.parametrize(
    ("schema", "instance"),
    [
        ("Settings", {k: v for k, v in SETTINGS_OK.items() if k != "high_risk_action_source"}),
        ("Settings", {**SETTINGS_OK, "high_risk_action_source": "USER"}),
        ("SettingsUpdate", {}),
        ("SettingsUpdate", {"high_risk_action": "ALLOW"}),
        ("SettingsUpdate", {"high_risk_action": "BLOCK", "classifier_model": "x"}),
        ("ErrorBody", {"code": "SETTING_LOCKED_X"}),
    ],
)
def test_settings_contract_rejects(schema, instance):
    assert not valid(schema, instance)


def test_settings_patch_responses():
    patch = DOC["paths"]["/v1/settings"]["patch"]
    assert set(patch["responses"]) == {"200", "403", "409", "415", "422", "503"}
    body = patch["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    assert body == "#/components/schemas/SettingsUpdate"


# history-data-controls（v0.7.0）：資料控制請求與回應的正負例。
@pytest.mark.parametrize(
    ("schema", "instance", "ok"),
    [
        (
            "RetentionUpdate",
            {"retention_days": 30, "expected_revision": 0, "acknowledge_deletion": True},
            True,
        ),
        ("RetentionUpdate", {"retention_days": None, "expected_revision": 3}, True),
        ("RetentionUpdate", {"retention_days": 7, "expected_revision": 0}, False),
        (
            "RetentionUpdate",
            {"retention_days": 30, "expected_revision": 0, "acknowledge_deletion": False},
            False,
        ),
        ("PurgeRequest", {"confirmation": "DELETE_ALL_CONVERSATIONS"}, True),
        ("PurgeRequest", {"confirmation": "delete"}, False),
        ("PurgeRequest", {}, False),
        ("PurgeResult", {"deleted": 500, "compacted": False, "backups": "failed"}, True),
        ("PurgeResult", {"deleted": 1, "compacted": True, "backups": "partial"}, False),
        ("ExportRequest", {"mode": "masked"}, True),
        ("ExportRequest", {"mode": "original", "confirm_plaintext": True}, True),
        ("ExportRequest", {"mode": "plain"}, False),
        ("ExportRequest", {"mode": "masked", "path": "/tmp/x"}, False),
        ("ErrorBody", {"code": "HISTORY_CONFIRMATION_REQUIRED"}, True),
        (
            "RetentionSettings",
            {
                "retention_days": None,
                "revision": 0,
                "last_sweep": {"status": "never", "at": None, "deleted": 0, "compacted": False},
            },
            True,
        ),
        (
            "RetentionSettings",
            {
                "retention_days": 60,
                "revision": 0,
                "last_sweep": {"status": "ok", "at": None, "deleted": 0, "compacted": True},
            },
            False,
        ),
    ],
)
def test_data_controls_contract(schema, instance, ok):
    assert valid(schema, instance) is ok


def test_data_controls_paths_present():
    # 後續卡依序升版；此處只守「資料控制自 0.7.0 起存在」。
    assert tuple(int(x) for x in DOC["info"]["version"].split(".")) >= (0, 7, 0)
    for path in ("/v1/conversations/retention", "/v1/conversations/purge", "/v1/conversations/export"):
        assert path in DOC["paths"]
    assert set(DOC["paths"]["/v1/conversations/retention"]) == {"get", "put"}


# provider-controls（v0.8.0）：控制端點與三處錯誤碼列舉。
ALL_ON = {"web_search": True, "providers": {"openai": True, "gemini": True, "anthropic": True}}


@pytest.mark.parametrize(
    ("instance", "ok"),
    [
        (ALL_ON, True),
        ({"web_search": False, "providers": {"openai": False, "gemini": True, "anthropic": False}}, True),
        ({"web_search": True, "providers": {"openai": True, "gemini": True}}, False),
        ({**ALL_ON, "extra": True}, False),
        ({"web_search": "true", "providers": ALL_ON["providers"]}, False),
        ({"web_search": True, "providers": {**ALL_ON["providers"], "ollama": True}}, False),
        ({"web_search": True, "providers": {**ALL_ON["providers"], "openai": 1}}, False),
    ],
)
def test_provider_controls_contract(instance, ok):
    assert valid("ProviderControls", instance) is ok


def failed_turn(code):
    return {
        "request_id": "00000000-0000-4000-8000-000000000000",
        "message": "合成",
        "target": {"provider": "openai", "model": "m"},
        "status": "failed",
        "result": None,
        "context": None,
        "error_code": code,
        "created_at": "2026-12-09T00:00:00Z",
    }


@pytest.mark.parametrize("code", ["PROVIDER_DISABLED", "PROVIDER_CONTROLS_UNAVAILABLE"])
def test_provider_control_codes_in_all_three_enums(code):
    assert valid("ErrorBody", {"code": code})
    assert valid("ConversationTurn", failed_turn(code))
    # 負例：確認 failed 分支確實在核列舉，否則上一行的通過不代表三處都改了。
    assert not valid("ConversationTurn", failed_turn("PROVIDER_PAUSED"))
    turn = DOC["components"]["schemas"]["ConversationTurn"]
    property_enum = turn["properties"]["error_code"]["anyOf"][0]["enum"]
    branch_enums = [
        rule["then"]["properties"]["error_code"]["enum"]
        for rule in turn["allOf"]
        if "error_code" in rule.get("then", {}).get("properties", {})
        and "enum" in rule["then"]["properties"]["error_code"]
    ]
    assert code in property_enum and branch_enums and all(code in e for e in branch_enums)


def test_provider_controls_paths_present():
    # 後續卡依序升版；此處只守「供應商控制自 0.8.0 起存在」（custom-instructions 升 0.9.0 時由 == 改 >=）。
    assert tuple(int(x) for x in DOC["info"]["version"].split(".")) >= (0, 8, 0)
    assert set(DOC["paths"]["/v1/provider-controls"]) == {"get", "put"}
    put = DOC["paths"]["/v1/provider-controls"]["put"]["responses"]
    assert set(put) == {"200", "403", "422", "503"}


# custom-instructions（v0.9.0）：自訂指示端點、InstructionsStatus 與 BLOCK ⇒ NONE 不變量；不得有備份端點。
WRITE_OK = {"text": "回答一律使用繁體中文。", "enabled": True}
BLOCKED = {**OK_CHAT, "level": "HIGH_RISK", "route": "BLOCK", "answer": None}
VERDICT = {"level": "SAFE", "reason_code": "CLEAN", "categories": [], "spans": [], "highlights": []}


@pytest.mark.parametrize(
    ("schema", "instance", "ok"),
    [
        ("CustomInstructionsWrite", WRITE_OK, True),
        ("CustomInstructionsWrite", {"text": "字" * 1500, "enabled": False}, True),
        ("CustomInstructionsWrite", {"text": "字" * 1501, "enabled": True}, False),
        ("CustomInstructionsWrite", {"text": "", "enabled": True}, False),
        ("CustomInstructionsWrite", {"text": " " + chr(10) + chr(9), "enabled": True}, False),
        ("CustomInstructionsWrite", {"text": "回答簡潔"}, False),
        ("CustomInstructionsWrite", {**WRITE_OK, "verdict": VERDICT}, False),
        (
            "CustomInstructions",
            {**WRITE_OK, "updated_at": "2026-12-09T00:00:00Z", "verdict": None},
            True,
        ),
        (
            "CustomInstructions",
            {**WRITE_OK, "updated_at": "2026-12-09T00:00:00Z", "verdict": VERDICT},
            True,
        ),
        ("CustomInstructions", {**WRITE_OK, "updated_at": "2026-12-09T00:00:00Z"}, False),
        (
            "CustomInstructions",
            {**WRITE_OK, "updated_at": "2026-12-09T00:00:00Z", "verdict": {**VERDICT, "evidence": "原文"}},
            False,
        ),
        ("ChatResponse", {**OK_CHAT, "instructions_status": "APPLIED"}, True),
        ("ChatResponse", {**OK_CHAT, "instructions_status": "APPLIED_MASKED"}, True),
        ("ChatResponse", OK_CHAT, True),
        ("ChatResponse", {**OK_CHAT, "instructions_status": "SKIPPED"}, False),
        (
            "ChatResponse",
            {**BLOCKED, "instructions_status": "APPLIED"},
            False,
        ),
        (
            "ChatResponse",
            {**BLOCKED, "instructions_status": "NONE"},
            True,
        ),
        (
            "ChatResponse",
            {**OK_CHAT, "level": "HIGH_RISK", "route": "LOCAL", "instructions_status": "WITHHELD"},
            True,
        ),
        ("ErrorBody", {"code": "INSTRUCTIONS_NOT_SET"}, True),
    ],
)
def test_custom_instructions_contract(schema, instance, ok):
    assert valid(schema, instance) is ok


def test_custom_instructions_paths_present():
    # 後續卡依序升版（device-fit-classifier 升 0.10.0 時由 == 改 >=）。
    assert tuple(int(x) for x in DOC["info"]["version"].split(".")) >= (0, 9, 0)
    item = DOC["paths"]["/v1/custom-instructions"]
    assert set(item) == {"get", "put", "delete"}
    assert set(item["put"]["responses"]) == {"200", "403", "415", "422", "503"}
    assert set(item["get"]["responses"]) == {"200", "403", "404", "503"}
    # 協調者裁：升版備份不經任何 HTTP 端點揭露。
    assert not [path for path in DOC["paths"] if "backup" in path]
    assert "VaultBackupList" not in DOC["components"]["schemas"]


# device-fit-classifier（v0.10.0）：顯卡預算比例端點；只影響下次 make dev 的推薦。
# 步距 0.05 以 description 表達、不用 multipleOf（浮點驗證器會誤判 0.15／0.3／0.6；負責人 2026-12-09 裁）。
# 契約層只守範圍與型別；非格點值（0.33）由 gateway 以整數步數回 422，守門在 test_device_fit_setting.py。
@pytest.mark.parametrize(
    ("schema", "instance", "ok"),
    [
        ("DeviceFit", {"vram_budget_ratio": 0.4, "source": "DEFAULT"}, True),
        ("DeviceFit", {"vram_budget_ratio": 0.5, "source": "RUNTIME"}, True),
        ("DeviceFit", {"vram_budget_ratio": 0.1, "source": "FALLBACK"}, True),
        ("DeviceFit", {"vram_budget_ratio": 0.9, "source": "RUNTIME"}, True),
        ("DeviceFit", {"vram_budget_ratio": 0.95, "source": "RUNTIME"}, False),
        ("DeviceFit", {"vram_budget_ratio": 0.05, "source": "RUNTIME"}, False),
        ("DeviceFit", {"vram_budget_ratio": 0.33, "source": "RUNTIME"}, True),
        ("DeviceFitUpdate", {"vram_budget_ratio": 0.15}, True),
        ("DeviceFitUpdate", {"vram_budget_ratio": 0.3}, True),
        ("DeviceFitUpdate", {"vram_budget_ratio": 0.6}, True),
        ("DeviceFitUpdate", {"vram_budget_ratio": 0.7}, True),
        ("DeviceFit", {"vram_budget_ratio": "0.5", "source": "RUNTIME"}, False),
        ("DeviceFit", {"vram_budget_ratio": 0.5, "source": "ENV"}, False),
        ("DeviceFit", {"vram_budget_ratio": 0.5}, False),
        ("DeviceFit", {"vram_budget_ratio": 0.5, "source": "RUNTIME", "model": "qwen3:4b"}, False),
        ("DeviceFitUpdate", {"vram_budget_ratio": 0.5}, True),
        ("DeviceFitUpdate", {"vram_budget_ratio": 0.95}, False),
        ("DeviceFitUpdate", {"vram_budget_ratio": 0.5, "source": "RUNTIME"}, False),
        ("DeviceFitUpdate", {}, False),
    ],
)
def test_device_fit_contract(schema, instance, ok):
    assert valid(schema, instance) is ok


def test_device_fit_paths_present():
    assert tuple(int(x) for x in DOC["info"]["version"].split(".")) >= (0, 10, 0)
    item = DOC["paths"]["/v1/device-fit"]
    assert set(item) == {"get", "put"}
    assert set(item["get"]["responses"]) == {"200", "403"}
    assert set(item["put"]["responses"]) == {"200", "403", "415", "422", "503"}
    assert item["get"]["responses"]["200"]["headers"]["Cache-Control"]["schema"]["const"] == "no-store"


# streaming-replies（v0.11.0）：兩條串流路徑、ChatResponse.stopped 與其不變量、LOCAL_UNAVAILABLE。
STOPPED = {**OK_CHAT, "answer": "", "stopped": True}


@pytest.mark.parametrize(
    ("schema", "instance", "ok"),
    [
        ("ChatResponse", STOPPED, True),
        (
            "ChatResponse",
            {**STOPPED, "answer": "已顯示的部分", "route": "CLOUD_MASKED", "level": "SENSITIVE"},
            True,
        ),
        ("ChatResponse", {**STOPPED, "route": "LOCAL", "requested_provider": "ollama"}, True),
        ("ChatResponse", OK_CHAT, True),
        ("ChatResponse", {**STOPPED, "level": "HIGH_RISK", "route": "BLOCK", "answer": None}, False),
        ("ChatResponse", {**STOPPED, "level": "HIGH_RISK", "route": "BLOCK", "answer": ""}, False),
        ("ChatResponse", {**STOPPED, "answer": None}, False),
        ("ChatResponse", {**STOPPED, "sources": [SRC]}, False),
        ("ChatResponse", {**OK_CHAT, "stopped": False}, False),
        ("ChatResponse", {**OK_CHAT, "stopped": None}, False),
        ("StreamDelta", {"text": "片段"}, True),
        ("StreamDelta", {"text": ""}, False),
        ("StreamDelta", {}, False),
        ("StreamDelta", {"text": "片段", "raw": "x"}, False),
        ("ErrorBody", {"code": "LOCAL_UNAVAILABLE"}, True),
    ],
)
def test_streaming_contract(schema, instance, ok):
    assert valid(schema, instance) is ok


def test_failed_turn_accepts_local_unavailable():
    turn = DOC["components"]["schemas"]["ConversationTurn"]
    property_codes = turn["properties"]["error_code"]["anyOf"][0]["enum"]
    failed = next(
        rule
        for rule in turn["allOf"]
        if rule["if"]["properties"]["status"].get("enum") == ["failed", "unknown"]
    )
    assert "LOCAL_UNAVAILABLE" in property_codes
    assert "LOCAL_UNAVAILABLE" in failed["then"]["properties"]["error_code"]["enum"]


def test_streaming_paths_present():
    assert tuple(int(x) for x in DOC["info"]["version"].split(".")) >= (0, 11, 0)
    for path, base in (
        ("/v1/chat/stream", "/v1/chat"),
        ("/v1/conversations/{conversation_id}/chat/stream", "/v1/conversations/{conversation_id}/chat"),
    ):
        post = DOC["paths"][path]["post"]
        ok = post["responses"]["200"]
        assert set(ok["content"]) == {"text/event-stream"}
        assert ok["headers"]["Cache-Control"]["schema"]["const"] == "no-store"
        # 200 之前的錯誤與非串流端點同一組狀態碼；上游錯誤只以 error 事件送，所以沒有 502。
        expected = set(DOC["paths"][base]["post"]["responses"]) - {"502"}
        assert set(post["responses"]) == expected
        assert post["requestBody"] == DOC["paths"][base]["post"]["requestBody"]
        for code, response in post["responses"].items():
            if code != "200":
                assert "text/event-stream" not in str(response)
    assert (
        DOC["paths"]["/v1/conversations/{conversation_id}/chat/stream"]["parameters"]
        == DOC["paths"]["/v1/conversations/{conversation_id}/chat"]["parameters"]
    )


class _UniqueKeyLoader(yaml.SafeLoader):
    """safe_load 遇重複鍵靜默以後者覆蓋；契約不得有重複鍵（streaming-replies 實作輪架構 B-1）。"""


def _unique_mapping(loader, node, deep=False):
    keys = [loader.construct_object(key, deep=deep) for key, _ in node.value]
    duplicated = {key for key in keys if keys.count(key) > 1}
    if duplicated:
        raise yaml.constructor.ConstructorError(
            None, None, f"重複鍵 {sorted(map(str, duplicated))}", node.start_mark
        )
    return yaml.SafeLoader.construct_mapping(loader, node, deep=deep)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping)


def test_contract_has_no_duplicate_keys():
    yaml.load((ROOT / "contracts" / "openapi.yaml").read_text(encoding="utf-8"), Loader=_UniqueKeyLoader)


def test_duplicate_key_loader_turns_red():
    with pytest.raises(yaml.constructor.ConstructorError):
        yaml.load("a:\n  b: 1\n  b: 2\n", Loader=_UniqueKeyLoader)


def test_chat_response_stopped_and_instructions_defaults():
    props = DOC["components"]["schemas"]["ChatResponse"]["properties"]
    assert props["instructions_status"].get("default") == "NONE"
    assert props["stopped"] == {
        "const": True,
        "description": props["stopped"]["description"],
    }
