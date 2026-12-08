import { readFileSync } from "node:fs";
import { contrastRatio, HIGHLIGHT_COLORS, MAX_ALPHA, MIN_ALPHA, mix, PAGE, SURFACE, TEXT } from "./highlightPreferences";

const pairs = Object.values(HIGHLIGHT_COLORS).flatMap((color) => [SURFACE, PAGE].flatMap((bg) => [MIN_ALPHA, MAX_ALPHA].map((alpha) => mix(color, bg, alpha))));

test("文字對疊色後背景的對比在最淡與最濃兩端都 ≥ 4.5", () => {
  for (const background of pairs) expect(contrastRatio(TEXT, background)).toBeGreaterThanOrEqual(4.5);
});

test("負例：文字色換成 #777 時必須不合格", () => {
  expect(pairs.some((background) => contrastRatio("#777777", background) < 4.5)).toBe(true);
});

test("CSS 色值與 highlightPreferences 同步", () => {
  const css = readFileSync("src/App.css", "utf-8");
  for (const [kind, color] of Object.entries(HIGHLIGHT_COLORS)) expect(css).toContain(`--hl-${kind}: ${color}`);
  expect(css).toMatch(/\.hl-block \{[^}]*text-decoration-style: solid/);
  expect(css).toMatch(/\.hl-mask \{[^}]*text-decoration-style: dotted/);
  expect(css).toMatch(/\.hl-allow \{[^}]*text-decoration-style: dashed/);
  expect(css).toMatch(/\.hl-card-button \{[^}]*min-height: 44px; min-width: 44px/);
});
