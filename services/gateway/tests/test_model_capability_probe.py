import asyncio
import json

import pytest
from controls_helpers import ALLOW
from pydantic import SecretStr

from hybrid_gateway import egress
from hybrid_gateway.egress import DispatchFailure

KEY = "sk-" + "0" * 40


def test_probe_uses_egress_secret_and_returns_sanitized_result(monkeypatch):
    seen = []
    monkeypatch.setattr(egress, "get_secret", lambda provider, *, vault: SecretStr(KEY))

    async def probe(provider, model, secret):
        seen.append((provider, model, secret.get_secret_value()))
        return {"provider": provider, "model": model, "medium": "passed", "search": "passed"}

    monkeypatch.setattr(egress, "probe_provider_capabilities", probe)
    result = asyncio.run(egress.probe_capabilities("openai", "gpt-6.1-sol", vault=object(), controls=ALLOW))

    assert result == {
        "provider": "openai",
        "model": "gpt-6.1-sol",
        "medium": "passed",
        "search": "passed",
    }
    assert seen == [("openai", "gpt-6.1-sol", KEY)]
    assert KEY not in json.dumps(result)


def test_probe_rejects_provider_result_containing_secret(monkeypatch):
    monkeypatch.setattr(egress, "get_secret", lambda provider, *, vault: SecretStr(KEY))

    async def probe(*args):
        return {"detail": KEY}

    monkeypatch.setattr(egress, "probe_provider_capabilities", probe)

    with pytest.raises(DispatchFailure) as error:
        asyncio.run(egress.probe_capabilities("openai", "gpt-6.1-sol", vault=object(), controls=ALLOW))

    assert error.value.code == "PROVIDER_ERROR"
    assert KEY not in str(error.value)


def test_probe_hides_provider_exception_and_missing_key(monkeypatch):
    monkeypatch.setattr(egress, "get_secret", lambda provider, *, vault: SecretStr(KEY))

    async def probe(*args):
        raise RuntimeError(KEY)

    monkeypatch.setattr(egress, "probe_provider_capabilities", probe)
    with pytest.raises(DispatchFailure) as provider_error:
        asyncio.run(egress.probe_capabilities("gemini", "gemini-3.8-flash", vault=object(), controls=ALLOW))
    assert provider_error.value.code == "PROVIDER_ERROR"
    assert KEY not in str(provider_error.value)

    monkeypatch.setattr(egress, "get_secret", lambda provider, *, vault: None)
    with pytest.raises(DispatchFailure) as missing:
        asyncio.run(
            egress.probe_capabilities("anthropic", "claude-sonnet-5-5", vault=object(), controls=ALLOW)
        )
    assert missing.value.code == "KEY_NOT_CONFIGURED"
