// 標示濃淡是介面偏好（override-three-choices UI1）：只存一個整數，讀到不合法的值一律回預設。
export const HIGHLIGHT_ALPHA_KEY = "hybrid-agent.highlight-alpha";
export const DEFAULT_ALPHA = 10;
export const MIN_ALPHA = 4;
export const MAX_ALPHA = 30;

// 與 App.css 的 --hl-* 變數同值；contrast.test.ts 以這組值驗 WCAG 對比。
export const SURFACE = "#1b2531";
export const PAGE = "#111820";
export const TEXT = "#e8edf5";
export const HIGHLIGHT_COLORS = { block: "#e5484d", mask: "#e2b93b", allow: "#3fb98a" } as const;

function valid(value: number): boolean {
  return Number.isInteger(value) && value >= MIN_ALPHA && value <= MAX_ALPHA;
}

export function readHighlightAlpha(): number {
  try {
    const raw = localStorage.getItem(HIGHLIGHT_ALPHA_KEY);
    if (raw === null || !/^\d{1,2}$/.test(raw)) return DEFAULT_ALPHA;
    const value = Number(raw);
    return valid(value) ? value : DEFAULT_ALPHA;
  } catch {
    return DEFAULT_ALPHA;
  }
}

export function applyHighlightAlpha(value: number): void {
  document.documentElement.style.setProperty("--hl-alpha", `${valid(value) ? value : DEFAULT_ALPHA}%`);
}

export function writeHighlightAlpha(value: number): void {
  const next = valid(value) ? value : DEFAULT_ALPHA;
  applyHighlightAlpha(next);
  try {
    localStorage.setItem(HIGHLIGHT_ALPHA_KEY, String(next));
  } catch {
    // 瀏覽器禁止儲存時，濃淡仍在本分頁生效。
  }
}

function rgb(hex: string): [number, number, number] {
  const n = Number.parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export function mix(color: string, background: string, alphaPercent: number): [number, number, number] {
  const a = alphaPercent / 100;
  const [c, b] = [rgb(color), rgb(background)];
  return [0, 1, 2].map((i) => Math.round(c[i] * a + b[i] * (1 - a))) as [number, number, number];
}

function luminance([r, g, b]: [number, number, number]): number {
  const linear = (v: number) => { const s = v / 255; return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; };
  return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b);
}

export function contrastRatio(text: string, background: [number, number, number]): number {
  const [a, b] = [luminance(rgb(text)), luminance(background)];
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}
