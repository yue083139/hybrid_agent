import css from "./App.css?raw";

function block(selector: string): Record<string, string> {
  const start = css.indexOf(selector + " {");
  expect(start).toBeGreaterThanOrEqual(0);
  const body = css.slice(start, css.indexOf("}", start));
  return Object.fromEntries([...body.matchAll(/(--[a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)].map((m) => [m[1], m[2].toLowerCase()]));
}
function luminance(hex: string) {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(a: string, b: string) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const PAIRS: [string, string][] = [
  ["--text", "--bg"], ["--text", "--panel"], ["--muted", "--bg"], ["--muted", "--panel"],
  ["--secondary-fg", "--bg"], ["--secondary-fg", "--panel"], ["--secondary-fg", "--nav-on-bg"], ["--text", "--input-bg"],
  ["--button-fg", "--button-bg"], ["--thinking-fg", "--panel"], ["--accent", "--bg"],
  ["--badge-safe-fg", "--badge-safe-bg"], ["--badge-sensitive-fg", "--badge-sensitive-bg"], ["--badge-high-fg", "--badge-high-bg"],
  ["--alert-fg", "--bg"], ["--alert-fg", "--panel"], ["--hl-block-fg", "--hl-block-bg"], ["--hl-mask-fg", "--hl-mask-bg"],
  ["--danger-fg", "--danger-bg"],
];
const dark = () => block(":root");
const light = () => block(':root[data-theme="light"]');

test("對比函式錯時會紅：#777 對 #fff 低於 4.5", () => {
  expect(contrast("#777777", "#ffffff")).toBeLessThan(4.5);
  expect(contrast("#000000", "#ffffff")).toBeCloseTo(21, 5);
});

test("淺色主題覆寫深色主題的每一個色彩變數", () => {
  const d = dark();
  expect(Object.keys(d).length).toBeGreaterThanOrEqual(PAIRS.length);
  expect(Object.keys(light()).sort()).toEqual(Object.keys(d).sort());
});

test.each([["深色", dark], ["淺色", light]])("%s主題所有文字與底色對比 ≥ 4.5:1", (_name, theme) => {
  const vars = theme();
  for (const [fg, bg] of PAIRS) {
    expect(vars[fg], fg).toBeDefined();
    expect(vars[bg], bg).toBeDefined();
    expect(contrast(vars[fg], vars[bg]), `${fg} 對 ${bg}`).toBeGreaterThanOrEqual(4.5);
  }
});

test("深色數值照現況不變", () => {
  const d = dark();
  expect([d["--bg"], d["--text"], d["--panel"], d["--hl-block-bg"], d["--hl-mask-bg"]]).toEqual(["#111820", "#e8edf5", "#1b2531", "#6b2a2a", "#68572c"]);
});

test("字級與程式碼換行規則存在", () => {
  expect(css).toMatch(/\[data-code-wrap="false"\] \.code-block \{[^}]*white-space: pre;/);
  for (const size of ["small", "medium", "large"]) expect(css).toContain(`[data-font-size="${size}"]`);
  expect(css).toMatch(/\.message, \.answer, \.code-block \{[^}]*font-size: var\(--message-font-size\)/);
  expect(css).toMatch(/\.thinking-body \{[^}]*font-size: calc\(var\(--message-font-size\) \* \.85\)/);
});
