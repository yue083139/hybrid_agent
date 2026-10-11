"""合成專用目錄；測試不使用真實使用者資料。"""

from pathlib import Path

import pytest

from hybrid_gateway.master_key import VaultUnavailable
from hybrid_gateway.storage_paths import data_paths, secure_directory


def test_default_paths_independent_of_cwd(tmp_path, monkeypatch):
    monkeypatch.setattr("hybrid_gateway.storage_paths.profile_root", lambda: tmp_path / "profile")
    first = data_paths()
    other = tmp_path / "worktree"
    other.mkdir()
    monkeypatch.chdir(other)
    assert data_paths() == first
    assert first.vault == tmp_path / "profile/vault.db"


def test_absolute_overrides(tmp_path):
    paths = data_paths(tmp_path / "data", tmp_path / "explicit/vault.db", tmp_path / "backups")
    assert paths.vault == tmp_path / "explicit/vault.db"
    assert paths.backups == tmp_path / "backups"


@pytest.mark.parametrize("path", ["relative", r"\\server\share\data"])
def test_unsafe_path_refused(path):
    with pytest.raises(VaultUnavailable):
        data_paths(Path(path))


def test_link_refused(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    try:
        link.symlink_to(real, target_is_directory=True)
    except OSError:
        pytest.skip("目前帳戶無建立連結權限")
    with pytest.raises(VaultUnavailable):
        data_paths(link)


def test_acl_failure_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "hybrid_gateway.storage_paths.directory_acl", lambda *a, **k: (_ for _ in ()).throw(OSError())
    )
    with pytest.raises(VaultUnavailable):
        secure_directory(tmp_path / "private")


def test_reparse_attribute_refused(tmp_path, monkeypatch):
    import stat
    from types import SimpleNamespace

    original = Path.lstat
    target = tmp_path / "reparse"
    target.mkdir()

    def info(path, *args, **kwargs):
        if path == target:
            return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "lstat", info)
    with pytest.raises(VaultUnavailable):
        data_paths(target)


def test_wide_existing_directory_refused(tmp_path):
    target = tmp_path / "wide"
    target.mkdir()
    if __import__("os").name != "nt":
        target.chmod(0o755)
    with pytest.raises(VaultUnavailable):
        secure_directory(target)


def test_cold_backup_rejects_wide_directory_before_docker(tmp_path, monkeypatch):
    from hybrid_gateway import history_ops

    target = tmp_path / "wide-backup"
    target.mkdir()
    if __import__("os").name != "nt":
        target.chmod(0o755)
    monkeypatch.setattr(history_ops, "gateway_stopped", lambda port: None)
    called = []
    monkeypatch.setattr(history_ops, "docker", lambda *args: called.append(args))
    with pytest.raises(
        (
            VaultUnavailable,
            __import__("hybrid_gateway.history_errors", fromlist=["HistoryError"]).HistoryError,
        )
    ):
        history_ops.cold_backup(target, 18424)
    assert called == []


def test_cold_backup_secures_copied_tree(tmp_path, monkeypatch):
    import json

    from hybrid_gateway import history_ops
    from hybrid_gateway.storage_paths import directory_acl, secure_file

    monkeypatch.setattr(history_ops, "gateway_stopped", lambda port: None)

    def docker(*args):
        if args[0] == "inspect":
            if "Labels" in args[2]:
                return b'{"hybrid_agent.history":"v1"}'
            return history_ops.IMAGE.encode()
        if args[0] == "cp":
            folder = Path(args[2])
            folder.mkdir()
            (folder / "appendonly.aof.manifest").write_text("synthetic manifest")
            (folder / "synthetic.aof").write_bytes(b"synthetic ciphertext")
        return b""

    monkeypatch.setattr(history_ops, "docker", docker)
    root = tmp_path / "backups"
    history_ops.cold_backup(root, 18424)
    folder = next(root.iterdir())
    assert json.loads((folder / "metadata.json").read_text())["complete"] is True
    directory_acl(root)
    directory_acl(folder)
    directory_acl(folder / "aof")
    for path in folder.rglob("*"):
        if path.is_file():
            secure_file(path)
