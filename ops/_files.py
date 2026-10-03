"""門禁共用：列出受檢檔案。含未追蹤但未被忽略的新檔，避免「還沒 git add 就漏檢」。"""
import subprocess
from pathlib import Path

BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pdf", ".woff", ".woff2", ".lock"}


def tracked_text_files(root: Path) -> list[Path]:
    out = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-co", "--exclude-standard", "-z"],
        check=True, capture_output=True,
    ).stdout.decode("utf-8")
    files = []
    for rel in filter(None, out.split("\0")):
        p = root / rel
        if p.suffix.lower() in BINARY_SUFFIXES or not p.is_file():
            continue
        files.append(p)
    return files
