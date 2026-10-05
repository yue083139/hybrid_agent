"""測試不可存取真實 OS 主密鑰。"""

import pytest


@pytest.fixture(autouse=True)
def isolated_master_key(monkeypatch):
    from hybrid_gateway import master_key

    monkeypatch.delenv("HYBRID_MASTER_KEY", raising=False)
    monkeypatch.setattr(master_key.keyring, "get_keyring", lambda: None)
