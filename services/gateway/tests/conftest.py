"""測試不可存取真實 OS 主密鑰。"""

import pytest


@pytest.fixture(autouse=True)
def isolated_master_key(monkeypatch, tmp_path, request):
    from hybrid_gateway import master_key, storage_lock, storage_paths

    # 權限真棧由 storage 測試覆蓋；其他單元測試不逐次啟動系統工具。
    if request.node.path.name not in {
        "test_storage_paths.py",
        "test_storage_bootstrap.py",
        "test_vault_persistence.py",
    }:
        monkeypatch.setattr(storage_paths, "access_acl", lambda *args, **kwargs: None)
    else:
        storage_paths.directory_acl(tmp_path, created=True)
    profile = tmp_path / "isolated-profile"
    monkeypatch.setattr(storage_paths, "profile_root", lambda: profile)
    monkeypatch.setattr(storage_lock, "profile_root", lambda: profile)
    monkeypatch.setenv("HYBRID_DATA_DIR", str(tmp_path / "isolated-data"))
    monkeypatch.delenv("HYBRID_HISTORY_MASTER_KEY", raising=False)

    monkeypatch.delenv("HYBRID_MASTER_KEY", raising=False)
    # 開發機環境變數會讓高危處置落到「鎖定」分支（settings-risk-action D2）。
    monkeypatch.delenv("HYBRID_HIGH_RISK_ACTION", raising=False)
    monkeypatch.setattr(master_key.keyring, "get_keyring", lambda: None)
    # 開發機根目錄 .env 不得滲入單元測試（env-file-root）；要測讀檔的測試自行傳 _env_file。
    from hybrid_gateway.config import Settings

    monkeypatch.setitem(Settings.model_config, "env_file", None)
