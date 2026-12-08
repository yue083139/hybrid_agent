import { vi } from "vitest";
import { DEFAULT_ALPHA, HIGHLIGHT_ALPHA_KEY, readHighlightAlpha, writeHighlightAlpha } from "./highlightPreferences";

afterEach(() => { localStorage.clear(); vi.restoreAllMocks(); });

test("不合法的值一律回預設 10", () => {
  for (const raw of ["3", "31", "abc", "10.5", "-5", ""]) {
    localStorage.setItem(HIGHLIGHT_ALPHA_KEY, raw);
    expect(readHighlightAlpha()).toBe(DEFAULT_ALPHA);
  }
  localStorage.removeItem(HIGHLIGHT_ALPHA_KEY);
  expect(readHighlightAlpha()).toBe(10);
});

test("邊界值 4 與 30 原樣讀回並套到 CSS 變數", () => {
  for (const value of [4, 30]) {
    writeHighlightAlpha(value);
    expect(localStorage.getItem(HIGHLIGHT_ALPHA_KEY)).toBe(String(value));
    expect(readHighlightAlpha()).toBe(value);
    expect(document.documentElement.style.getPropertyValue("--hl-alpha")).toBe(`${value}%`);
  }
});

test("儲存不可用時不崩潰且回預設", () => {
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("blocked"); });
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("blocked"); });
  expect(readHighlightAlpha()).toBe(10);
  expect(() => writeHighlightAlpha(20)).not.toThrow();
  expect(document.documentElement.style.getPropertyValue("--hl-alpha")).toBe("20%");
});
