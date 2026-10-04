"""以 Codex 起獨立唯讀評審會話（卡 codex-parity）：Claude 的 finder-tail 子代理在 Codex 的對應做法。

提示詞＝.claude/agents/finder-tail-<通道>.md 本文（去 frontmatter）＋派單檔全文＋執行環境說明，
與 Claude 派單同一份骨架；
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


def venv_python(workdir: Path) -> Path | None:
    for rel in ("services/gateway/.venv/Scripts/python.exe", "services/gateway/.venv/bin/python"):
        if (workdir / rel).is_file():
            return workdir / rel
    return None


def environment_notes(workdir: Path) -> str:
    # 唯讀沙箱內 uv 寫不了快取、裸 python 在 Windows 可能解析到 WindowsApps 空殼：
    # 不給這段，評審員跑不了任何測試、只能讀碼，
    # 與 Claude 評審員「自己跑指令證偽」不等效（codex-parity 實跑發現）
    py = venv_python(workdir)
    if py is None:
        return "## 執行環境\n\n無 services/gateway/.venv：無法實跑測試，回報須寫明「未實跑」。\n"
    return (
        "## 執行環境（由 ops/review_codex.py 附加）\n\n"
        f"- 唯讀沙箱：不要用 uv、不要用裸 python；一律用 `{py}` 並加 `-B`。\n"
        "- 跑 pytest 加 `-p no:cacheprovider`，例如 "
        f"`{py} -B -m pytest -q -p no:cacheprovider ops/tests`。\n"
        f"- 門禁腳本直接執行，例如 `{py} -B ops/sync_agents.py --check .`。\n"
        "- 指令跑不起來時，回報中寫明哪一條「未實跑」與原樣錯誤，不得當作通過。\n"
    )


def build_prompt(channel: str, dispatch: Path, workdir: Path = ROOT) -> str:
    agent = (ROOT / ".claude" / "agents" / f"{CHANNELS[channel]}.md").read_text(encoding="utf-8")
    body = _FRONTMATTER.sub("", agent, count=1)
    return (f"{body.strip()}\n\n# 派單全文\n\n{dispatch.read_text(encoding='utf-8').strip()}\n\n"
            f"{environment_notes(workdir)}")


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
    workdir = a.workdir.resolve()
    out = a.dispatch.with_name(f"{a.dispatch.stem}.review-{a.channel}.md")
    prompt = build_prompt(a.channel, a.dispatch, workdir)
    cmd = build_command(a.codex, workdir, out)
    if a.dry_run:
        print(" ".join(cmd))
        print(prompt)
        return 0
    rc = subprocess.run(cmd, input=prompt, text=True, encoding="utf-8").returncode
    print(f"review-codex: 退出碼 {rc}，回報 {out}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
