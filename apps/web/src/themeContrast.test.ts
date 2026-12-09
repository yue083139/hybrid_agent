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

// workspace-sidebars 決策 4：分組面板與連結配色（M-183）。
const GROUP_PAIRS: [string, string][] = [
  ["--link", "--panel"], ["--link", "--group-bg"], ["--link-visited", "--panel"], ["--link-visited", "--group-bg"],
  ["--text", "--group-bg"], ["--muted", "--group-bg"], ["--alert-fg", "--group-bg"], ["--secondary-fg", "--group-bg"], ["--accent", "--group-bg"],
];
test.each([["深色", dark], ["淺色", light]])("%s主題分組面板與連結對比 ≥ 4.5:1（M-183）", (_name, theme) => {
  const vars = theme();
  for (const [fg, bg] of GROUP_PAIRS) {
    expect(vars[fg], fg).toBeDefined();
    expect(vars[bg], bg).toBeDefined();
    expect(contrast(vars[fg], vars[bg]), `${fg} 對 ${bg}`).toBeGreaterThanOrEqual(4.5);
  }
});

// 找出某選擇器（不在任何 @media 內）的宣告；jsdom 不套用瀏覽器預設樣式，只能解析樣式表。
function topLevel(source: string): string {
  let out = "";
  let depth = 0;
  let inMedia = false;
  for (let i = 0; i < source.length; i++) {
    if (source.startsWith("@media", i) && depth === 0) inMedia = true;
    const ch = source[i];
    if (ch === "{") depth++;
    if (!inMedia) out += ch;
    if (ch === "}") { depth--; if (depth === 0 && inMedia) { inMedia = false; } }
  }
  return out;
}
function mediaBlocks(source: string, query: string): string[] {
  const blocks: string[] = [];
  let from = 0;
  for (;;) {
    const at = source.indexOf(`@media (${query})`, from);
    if (at < 0) return blocks;
    const open = source.indexOf("{", at);
    let depth = 0;
    let end = open;
    for (; end < source.length; end++) {
      if (source[end] === "{") depth++;
      if (source[end] === "}" && --depth === 0) break;
    }
    blocks.push(source.slice(open + 1, end));
    from = end;
  }
}
function rules(source: string, selector: RegExp): string {
  return [...source.replace(/\/\*[\s\S]*?\*\//g, "").matchAll(/([^{}]+)\{([^{}]*)\}/g)].filter((m) => m[1].split(",").some((s) => selector.test(s.trim()))).map((m) => m[2]).join(";");
}

test("連結取主題變數，不落回瀏覽器預設藍（M-183）", () => {
  const top = topLevel(css);
  expect(rules(top, /^a$/)).toMatch(/color:\s*var\(--link\)/);
  expect(rules(top, /^a:visited$/)).toMatch(/color:\s*var\(--link-visited\)/);
  expect(rules(top, /^\.settings-group$/)).toMatch(/background:\s*var\(--group-bg\)/);
});

test("規則解析錯時會紅：無連結規則的樣式表取不到 var(--link)", () => {
  expect(rules("b { color: var(--link); } a:hover { color: red; }", /^a$/)).not.toMatch(/var\(--link\)/);
  expect(rules(topLevel("@media (min-width: 1px) { a { color: var(--link); } }"), /^a$/)).toBe("");
});

// workspace-sidebars 決策 6：開關、分段按鈕（M-185）。
test.each([["深色", dark], ["淺色", light]])("%s主題開關兩態對分組底色 ≥ 3:1、圓鈕對兩態 ≥ 3:1（M-185）", (_name, theme) => {
  const vars = theme();
  for (const [fg, bg] of [["--switch-on", "--group-bg"], ["--switch-off", "--group-bg"], ["--switch-knob", "--switch-on"], ["--switch-knob", "--switch-off"]]) {
    expect(vars[fg], fg).toBeDefined();
    expect(contrast(vars[fg], vars[bg]), `${fg} 對 ${bg}`).toBeGreaterThanOrEqual(3);
  }
});

test("開關與分段按鈕保留原生 input、自繪外觀、有焦點框且與文字置中（M-185）", () => {
  const top = topLevel(css);
  for (const kind of ["switch", "segmented"]) {
    const input = rules(top, new RegExp(`^\\.${kind} input$`));
    expect(input, kind).toMatch(/appearance:\s*none/);
    expect(input, kind).toMatch(/width:/);
    expect(input, kind).toMatch(/margin(-top)?:/);
    expect(rules(top, new RegExp(`^\\.${kind}$`)), kind).toMatch(/align-items:\s*center/);
    expect(top, kind).toMatch(new RegExp(`\\.${kind}[^{]*input:focus-visible[^{]*\\{`));
  }
  for (const space of ["--space-1", "--space-2", "--space-3"]) expect(css).toMatch(new RegExp(`${space}:\\s*[0-9.]+rem`));
});

const SOURCES = import.meta.glob(["./*.tsx", "!./*.test.tsx", "!./renderChat.tsx"], { query: "?raw", import: "default", eager: true }) as Record<string, string>;
// 每個勾選的最近外層 <label 帶 switch；每個單選的最近外層 <label 位於 className="segmented" 之後且該容器未關閉。
function wrapped(source: string): string[] {
  const bad: string[] = [];
  for (const m of source.matchAll(/<input\b[^>]*type="(checkbox|radio)"/g)) {
    const before = source.slice(0, m.index);
    const label = before.lastIndexOf("<label");
    if (label < 0 || before.lastIndexOf("</label>") > label) { bad.push(m[0]); continue; }
    if (m[1] === "checkbox" && !/^<label className="switch"/.test(before.slice(label))) bad.push(m[0]);
    if (m[1] === "radio") {
      const group = before.lastIndexOf('className="segmented"');
      if (group < 0 || before.slice(group).includes("</div>")) bad.push(m[0]);
    }
  }
  return bad;
}

test("全 web 原始碼的勾選與單選仍為原生 input，且外層為 .switch／位於 .segmented 內（M-185）", () => {
  const all = Object.entries(SOURCES);
  expect(all.length).toBeGreaterThan(5);
  const inputs = all.flatMap(([, source]) => [...source.matchAll(/type="(checkbox|radio)"/g)]);
  expect(inputs.length).toBeGreaterThanOrEqual(6);
  for (const [file, source] of all) expect(wrapped(source), file).toEqual([]);
  expect(all.some(([, source]) => /role="(checkbox|radio|switch)"/.test(source))).toBe(false);
});

test("外層檢查錯時會紅：裸勾選與未包分段的單選被抓出", () => {
  expect(wrapped('<label><input type="checkbox" />甲</label>')).toHaveLength(1);
  expect(wrapped('<div className="segmented"></div><label><input type="radio" />乙</label>')).toHaveLength(1);
  expect(wrapped('<label className="switch"><input type="checkbox" />甲</label><div className="segmented"><label><input type="radio" />乙</label></div>')).toEqual([]);
});

// workspace-sidebars 決策 7：主選單列與三條側欄 sticky（M-186）。
test("主選單列任何寬度固定於頂端；寬螢幕下三條側欄 sticky 於選單列下方並各自內捲（M-186）", () => {
  const top = topLevel(css);
  const nav = rules(top, /^\.main-nav$/);
  expect(nav).toMatch(/position:\s*sticky/);
  expect(nav).toMatch(/top:\s*0/);
  expect(nav).toMatch(/z-index:\s*\d+/);
  expect(nav).toMatch(/background:\s*var\(--bg\)/);
  expect(css).toMatch(/--nav-height:\s*[0-9.]+rem/);
  for (const [selector, query] of [["history-sidebar", "min-width: 701px"], ["inspector", "min-width: 1001px"], ["settings-nav", "min-width: 761px"]]) {
    expect(rules(top, new RegExp(`^\\.${selector}$`)), selector).not.toMatch(/position:\s*sticky/);
    const wide = mediaBlocks(css, query).map((block) => rules(block, new RegExp(`^\\.${selector}$`))).join(";");
    expect(wide, selector).toMatch(/position:\s*sticky/);
    expect(wide, selector).toMatch(/top:\s*calc\(var\(--nav-height\) \+ var\(--space-2\)\)/);
    expect(wide, selector).toMatch(/max-height:\s*calc\(100vh - var\(--nav-height\)/);
    expect(wide, selector).toMatch(/overflow-y:\s*auto/);
  }
  const narrow = mediaBlocks(css, "max-width: 700px").map((block) => rules(block, /^\.history-sidebar$/)).join(";");
  expect(narrow).toMatch(/position:\s*fixed/);
  expect(narrow).toMatch(/z-index:\s*(\d+)/);
  const navZ = Number(/z-index:\s*(\d+)/.exec(nav)![1]);
  expect(Number(/z-index:\s*(\d+)/.exec(narrow)![1])).toBeGreaterThan(navZ);
  expect(Number(/z-index:\s*(\d+)/.exec(rules(top, /^\.risk-dialog-backdrop$/))![1])).toBeGreaterThan(navZ);
});

test("sticky 解析錯時會紅：只在頂層宣告 sticky 的側欄被抓出", () => {
  const bad = ".inspector { position: sticky; }";
  expect(rules(topLevel(bad), /^\.inspector$/)).toMatch(/sticky/);
  expect(mediaBlocks(bad, "min-width: 1001px")).toEqual([]);
});

// edge-anchored-layout：外框撐滿視窗、側欄貼兩側邊距，不再以固定寬度置中（M-189）。
test("外框不以固定最大寬度置中，左右邊距取 --shell-gutter；設定內容區靠左且有上限（M-189）", () => {
  const top = topLevel(css);
  const shell = rules(top, /^\.app-shell$/);
  expect(shell).not.toBe("");
  expect(shell).not.toMatch(/max-width/);
  expect(shell).not.toMatch(/margin[a-z-]*:[^;]*auto/);
  expect(shell).not.toMatch(/(^|;)\s*width:/);
  expect(shell).toMatch(/padding[^;]*var\(--shell-gutter\)/);
  expect(rules(top, /^:root$/)).toMatch(/--shell-gutter:\s*clamp\(/);
  const content = rules(top, /^\.settings-content$/);
  expect(content).toMatch(/max-width:\s*60rem/);
  expect(content).not.toMatch(/margin[^;]*auto/);
});

test("中間對話區與輸入框設 60rem 閱讀上限並置中（M-189）", () => {
  const top = topLevel(css);
  for (const selector of [/^\.workspace-body$/, /^\.workspace > \.composer$/]) {
    const body = rules(top, selector);
    expect(body, String(selector)).toMatch(/max-width:\s*60rem/);
    expect(body, String(selector)).toMatch(/justify-self:\s*center/);
    // 少了 width: 100% 時 justify-self: center 會讓格線項目縮成內容寬度；後加的覆寫規則也要擋（實作輪評審 m1）。
    expect(body, String(selector)).toMatch(/(^|;)\s*width:\s*100%/);
    expect(body, String(selector)).not.toMatch(/max-width:\s*none|justify-self:\s*(start|end|stretch|normal)/);
  }
});

test("外框解析錯時會紅：置中的舊外框被抓出", () => {
  const old = ".app-shell { max-width: 1080px; margin: 0 auto; padding: 2rem 2.5rem 4rem; }";
  expect(rules(topLevel(old), /^\.app-shell$/)).toMatch(/max-width/);
  expect(rules(topLevel(old), /^\.app-shell$/)).not.toMatch(/var\(--shell-gutter\)/);
});

// edge-anchored-layout 決策 5：按鈕內距加大、按鈕之間統一取 --button-gap（M-190）。
const BUTTON_ROWS = [/^\.main-nav$/, /^\.actions$/, /^\.settings-nav$/, /^\.hl-card-actions$/, /^\.mark-toolbar$/, /^\.mark-list$/, /^\.mark-list li$/];
test("按鈕內距加大、按鈕列間距統一取 --button-gap（M-190）", () => {
  const top = topLevel(css);
  const button = rules(top, /^button$/);
  expect(button).toMatch(/padding:\s*\.7rem 1\.25rem/);
  expect(button).toMatch(/line-height:\s*1\.4/);
  const gap = rules(top, /^:root$/).match(/--button-gap:\s*([.\d]+)rem/);
  expect(Number(gap?.[1])).toBeGreaterThanOrEqual(0.75);
  for (const selector of BUTTON_ROWS) expect(rules(top, selector), String(selector)).toMatch(/(^|;)\s*gap:\s*var\(--button-gap\)/);
  expect(rules(top, /^\.history-item$/)).toMatch(/margin-top:\s*\.75rem/);
});

test("按鈕列解析錯時會紅：寫死 6px 的列被抓出", () => {
  expect(rules(".mark-toolbar { display: flex; gap: 6px; }", /^\.mark-toolbar$/)).not.toMatch(/gap:\s*var\(--button-gap\)/);
});

test("標示卡片標題大字粗體（edge-anchored-layout 決策 6）", () => {
  const title = rules(topLevel(css), /^\.hl-card-word$/);
  expect(title).toMatch(/font-size:\s*1\.25rem/);
  expect(title).toMatch(/font-weight:\s*700/);
});
