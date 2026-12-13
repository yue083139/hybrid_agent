import { vi } from "vitest";
import { DEFAULT_PREFERENCES, loadPreferences, savePreferences, UI_PREFERENCES_KEY } from "./uiPreferences";

const FIELDS = ["autoScroll", "codeWrap", "fontSize", "inspectorOpen", "notifyDone", "sendKey", "sidebarOpen", "theme", "thinkingOpen"];

afterEach(() => vi.restoreAllMocks());

test("預設值等於現況", () => {
  expect(DEFAULT_PREFERENCES).toEqual({
    thinkingOpen: false, theme: "light", fontSize: "medium", sendKey: "ctrl-enter",
    autoScroll: false, codeWrap: true, sidebarOpen: true, inspectorOpen: true, notifyDone: false,
  });
  expect(loadPreferences()).toEqual(DEFAULT_PREFERENCES);
});

test("單欄越界只讓該欄回預設，其餘保留", () => {
  localStorage.setItem(UI_PREFERENCES_KEY, JSON.stringify({ theme: "neon", fontSize: "large", autoScroll: "yes", sidebarOpen: false }));
  expect(loadPreferences()).toEqual({ ...DEFAULT_PREFERENCES, fontSize: "large", sidebarOpen: false });
});

test.each([["{壞"], ["[]"], ["null"], ['"light"'], ["123"], [JSON.stringify({ theme: "light", pad: "x".repeat(1100) })]])("解析失敗、非物件或過長一律全預設：%s", (raw) => {
  localStorage.setItem(UI_PREFERENCES_KEY, raw);
  expect(loadPreferences()).toEqual(DEFAULT_PREFERENCES);
});

test("寫入只含白名單九欄，未知欄位捨棄", () => {
  savePreferences({ ...DEFAULT_PREFERENCES, theme: "light", extra: "合成對話內容" } as never);
  const stored = JSON.parse(localStorage.getItem(UI_PREFERENCES_KEY)!);
  expect(Object.keys(stored).sort()).toEqual(FIELDS);
  expect(stored.theme).toBe("light");
  expect(Object.keys(localStorage)).toEqual([UI_PREFERENCES_KEY]);
});

test("儲存不可用時不崩潰，只在本分頁生效", () => {
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("QuotaExceededError"); });
  expect(() => savePreferences({ ...DEFAULT_PREFERENCES, fontSize: "large" })).not.toThrow();
  expect(loadPreferences().fontSize).toBe("large");
  vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => { throw new Error("SecurityError"); });
  expect(() => loadPreferences()).not.toThrow();
});

test("讀取不寫入儲存", () => {
  const spy = vi.spyOn(Storage.prototype, "setItem");
  loadPreferences();
  expect(spy).not.toHaveBeenCalled();
});

// workspace-sidebars 決策 9（M-188）：inspectorOpen 為同一偏好鍵內的白名單欄位，預設 true。
test.each([[false, false], [true, true], ["no", true], [0, true], [null, true]])("inspectorOpen 存 %o 讀回 %o", (stored, expected) => {
  localStorage.setItem(UI_PREFERENCES_KEY, JSON.stringify({ inspectorOpen: stored }));
  expect(loadPreferences().inspectorOpen).toBe(expected);
});

// reply-notify 決策 1：notifyDone 為同一偏好鍵內的白名單欄位，預設 false（不主動打擾）。
test.each([[true, true], [false, false], ["yes", false], [1, false], [null, false]])("notifyDone 存 %o 讀回 %o", (stored, expected) => {
  localStorage.setItem(UI_PREFERENCES_KEY, JSON.stringify({ notifyDone: stored }));
  expect(loadPreferences().notifyDone).toBe(expected);
});
