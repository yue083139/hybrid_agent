"""provider-controls web 變異探針：逐一改壞前端停用判斷，確認 ProviderControls.test.tsx 轉紅後還原。"""

import pathlib
import re
import shutil
import subprocess
import sys

root = pathlib.Path(__file__).resolve().parents[1] / "apps" / "web"
muts = [
    (
        "App 停用者仍請求模型清單",
        "src/App.tsx",
        'if (page !== "chat" || provider === "ollama" || !providerEnabled(provider)) return;',
        'if (page !== "chat" || provider === "ollama") return;',
    ),
    ("App 選單不標停用", "src/App.tsx", "disabled={controls.shownDisabled(p)}", "disabled={false}"),
    (
        "解析放過多餘鍵",
        "src/api.ts",
        'if (Object.keys(v).sort().join() !== "providers,web_search"'
        ' || typeof v.web_search !== "boolean") throw invalid();',
        'if (typeof v.web_search !== "boolean") throw invalid();',
    ),
    (
        "讀取失敗改視為全啟用",
        "src/providerControls.ts",
        ".catch(() => { if (alive) { setControls(ALL_DISABLED); setFailed(true); } });",
        ".catch(() => { if (alive) { setControls({ web_search: true,"
        " providers: { openai: true, gemini: true, anthropic: true } }); setFailed(true); } });",
    ),
    (
        "會話停用者仍請求模型清單",
        "src/Conversations.tsx",
        "||models[modelKey]||!providerEnabled(target.provider))return;",
        "||models[modelKey])return;",
    ),
]


def run():
    r = subprocess.run(  # noqa: S603 — 固定參數列，非外部輸入
        [shutil.which("npx") or "npx", "vitest", "run", "src/ProviderControls.test.tsx"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    out = re.sub(r"\x1b\[[0-9;]*m", "", r.stdout + r.stderr)
    line = next((row.strip() for row in out.splitlines() if row.strip().startswith("Tests ")), "?")
    return r.returncode, line


code, line = run()
print(f"基線（未變異）: 退出碼 {code} {line}")
ok = code == 0
for name, f, a, b in muts:
    p = root / f
    orig = p.read_bytes()
    s = orig.decode("utf-8")
    assert s.count(a) == 1, name
    try:
        p.write_bytes(s.replace(a, b).encode("utf-8"))
        code, line = run()
    finally:
        p.write_bytes(orig)
    print(f"變異 {name}: 退出碼 {code} {line}")
    ok = ok and code != 0
print("web 變異全數轉紅" if ok else "有變異未轉紅")
sys.exit(0 if ok else 1)
