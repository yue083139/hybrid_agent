"""以 Codex 起獨立唯讀評審會話（卡 codex-parity）：Claude 的 finder-tail 子代理在 Codex 的對應做法。

提示詞＝.claude/agents/finder-tail-<通道>.md 本文（去 frontmatter）＋派單檔全文，與 Claude 派單同一份骨架；
以 `codex exec --sandbox read-only --ephemeral` 執行：沙箱保證評審員改不了工作樹，
「禁改工作樹」由機制而非自律守。
回報寫到派單檔同目錄的 <派單檔名>.review-<通道>.md。

用法：python ops/review_codex.py <red|arch> <派單檔> [工作樹] [--codex <codex 執行檔>] [--dry-run]
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHANNELS = {"red": "finder-tail-red", "arch": "finder-tail-arch"}
_FRONTMATTER = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.S)


def build_prompt(channel: str, dispatch: Path) -> str:
    agent = (ROOT / ".claude" / "agents" / f"{CHANNELS[channel]}.md").read_text(encoding="utf-8")
    body = _FRONTMATTER.sub("", agent, count=1)
    return f"{body.strip()}\n\n# 派單全文\n\n{dispatch.read_text(encoding='utf-8').strip()}\n"


def build_command(codex: str, workdir: Path, out: Path) -> list[str]:
    return [codex, "exec", "--sandbox", "read-only", "--ephemeral", "-C", str(workdir), "-o", str(out), "-"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("channel", choices=sorted(CHANNELS))
    ap.add_argument("dispatch", type=Path)
    ap.add_argument("workdir", type=Path, nargs="?", default=ROOT)
    ap.add_argument("--codex", default="codex")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    out = a.dispatch.with_name(f"{a.dispatch.stem}.review-{a.channel}.md")
    prompt = build_prompt(a.channel, a.dispatch)
    cmd = build_command(a.codex, a.workdir.resolve(), out)
    if a.dry_run:
        print(" ".join(cmd))
        print(prompt)
        return 0
    rc = subprocess.run(cmd, input=prompt, text=True, encoding="utf-8").returncode
    print(f"review-codex: 退出碼 {rc}，回報 {out}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
