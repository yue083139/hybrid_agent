"""門禁的負例：證明「錯時會紅」（CLAUDE.md 基本紀律「先對標、多方向驗證」）。"""
import subprocess
import sys
from pathlib import Path

import pytest

OPS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(OPS))

import gate_secrets  # noqa: E402
import gate_zh_hant  # noqa: E402


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def test_zh_hant_flags_simplified(repo: Path):
    (repo / "a.md").write_text("這是繁體\n" + chr(0x8FD9) + "是簡體\n", encoding="utf-8")
    assert gate_zh_hant.scan(repo) == [f"a.md:2: 簡體字 {chr(0x8FD9)}"]


def test_zh_hant_passes_traditional_and_ambiguous(repo: Path):
    # 于、后、里、并、准 在繁體也有正當用法，刻意不收
    (repo / "a.md").write_text("這是繁體，皇后在公里外並准于此\n", encoding="utf-8")
    assert gate_zh_hant.scan(repo) == []


def test_zh_hant_allow_mark(repo: Path):
    (repo / "a.md").write_text(chr(0x8FD9) + " zh-hant: allow\n", encoding="utf-8")
    assert gate_zh_hant.scan(repo) == []


def test_zh_hant_covers_untracked_new_file(repo: Path):
    (repo / "new.py").write_text("# " + chr(0x4E2A) + "\n", encoding="utf-8")
    assert len(gate_zh_hant.scan(repo)) == 1


@pytest.mark.parametrize("secret", [
    "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2",
    "sk-proj-" + "A1b2C3d4E5f6G7h8I9j0K1l2",
    "AKIA" + "ABCDEFGH12345678",
    "AIza" + "B" * 35,
    "ghp_" + "c" * 36,
    "-----BEGIN " + "PRIVATE KEY-----",
])
def test_secrets_flags_real_shapes(repo: Path, secret: str):
    (repo / "conf.txt").write_text(f"key={secret}\n", encoding="utf-8")
    hits = gate_secrets.scan(repo)
    assert len(hits) == 1
    assert secret not in hits[0]  # 門禁輸出不得回顯金鑰


@pytest.mark.parametrize(
    "fixture", ["sk-" + "0" * 24, "AKIA" + "0" * 16, "AIza" + "0" * 35, "ghp_" + "0" * 36]
)
def test_secrets_passes_zero_fixtures(repo: Path, fixture: str):
    (repo / "conf.txt").write_text(f"key={fixture}\n", encoding="utf-8")
    assert gate_secrets.scan(repo) == []


def test_gate_exit_codes(repo: Path):
    (repo / "a.md").write_text("AKIA" + "ABCDEFGH12345678\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(OPS / "gate_secrets.py"), str(repo)], capture_output=True)
    assert r.returncode == 1
    (repo / "a.md").write_text("ok\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(OPS / "gate_secrets.py"), str(repo)], capture_output=True)
    assert r.returncode == 0
