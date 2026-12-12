import { useSyncExternalStore, type KeyboardEvent } from "react";

export const UI_PREFERENCES_KEY = "hybrid-agent.ui-preferences";

export type UiPreferences = {
  thinkingOpen: boolean;
  theme: "system" | "light" | "dark";
  fontSize: "small" | "medium" | "large";
  sendKey: "enter" | "ctrl-enter";
  autoScroll: boolean;
  codeWrap: boolean;
  sidebarOpen: boolean;
  inspectorOpen: boolean;
  notifyDone: boolean;
};

// 預設值等於加入偏好前的畫面與操作（settings-preferences D2），唯主題改淺色（unified-soft-ui 決策 2，與 App.css 無屬性預設同步）。
export const DEFAULT_PREFERENCES: UiPreferences = Object.freeze({
  thinkingOpen: false, theme: "light", fontSize: "medium", sendKey: "ctrl-enter",
  autoScroll: false, codeWrap: true, sidebarOpen: true, inspectorOpen: true, notifyDone: false,
});

const ALLOWED: { [K in keyof UiPreferences]: readonly UiPreferences[K][] } = {
  thinkingOpen: [true, false], theme: ["system", "light", "dark"], fontSize: ["small", "medium", "large"],
  sendKey: ["enter", "ctrl-enter"], autoScroll: [true, false], codeWrap: [true, false], sidebarOpen: [true, false],
  inspectorOpen: [true, false], notifyDone: [true, false],
};
const FIELDS = Object.keys(ALLOWED) as (keyof UiPreferences)[];
const MAX_RAW = 1024;

function sanitize(value: unknown): UiPreferences {
  if (!value || typeof value !== "object" || Array.isArray(value)) return DEFAULT_PREFERENCES;
  const source = value as Record<string, unknown>;
  const result: Record<string, unknown> = {};
  for (const field of FIELDS) {
    const candidate = source[field];
    result[field] = (ALLOWED[field] as readonly unknown[]).includes(candidate) ? candidate : DEFAULT_PREFERENCES[field];
  }
  return result as UiPreferences;
}

function parse(raw: string | null): UiPreferences {
  if (raw === null || raw.length > MAX_RAW) return DEFAULT_PREFERENCES;
  try { return sanitize(JSON.parse(raw)); } catch { return DEFAULT_PREFERENCES; }
}

function readRaw(): string | null | undefined {
  try { return localStorage.getItem(UI_PREFERENCES_KEY); } catch { return undefined; }
}

let cache: { raw: string | null | undefined; value: UiPreferences } = { raw: null, value: DEFAULT_PREFERENCES };
// 寫入失敗時只在本分頁生效；儲存內容之後被他處改動即作廢，以儲存為準。
let unsaved: { raw: string | null | undefined; value: UiPreferences } | null = null;
const listeners = new Set<() => void>();

export function loadPreferences(): UiPreferences {
  const raw = readRaw();
  if (unsaved && unsaved.raw === raw) return unsaved.value;
  unsaved = null;
  if (raw === undefined) return cache.value;
  if (raw !== cache.raw) cache = { raw, value: parse(raw) };
  return cache.value;
}

export function savePreferences(next: UiPreferences): void {
  const value = sanitize(next);
  const before = readRaw();
  try {
    const raw = JSON.stringify(value);
    localStorage.setItem(UI_PREFERENCES_KEY, raw);
    unsaved = null;
    cache = { raw, value };
  } catch {
    unsaved = { raw: before, value };
  }
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function useUiPreferences(): [UiPreferences, (patch: Partial<UiPreferences>) => void] {
  const preferences = useSyncExternalStore(subscribe, loadPreferences);
  return [preferences, (patch) => savePreferences({ ...loadPreferences(), ...patch })];
}

// 組字中的 Enter 是選字（注音、倉頡），不得送出；Safari 於選字後的 keydown 僅以 keyCode 229 標示。
export function submitOnKey(event: KeyboardEvent<HTMLTextAreaElement>, sendKey: UiPreferences["sendKey"]): void {
  if (event.key !== "Enter" || event.nativeEvent.isComposing || event.keyCode === 229) return;
  const wants = sendKey === "enter" ? !event.shiftKey && !event.ctrlKey && !event.metaKey && !event.altKey : event.ctrlKey || event.metaKey;
  if (!wants) return;
  event.preventDefault();
  const form = event.currentTarget.form;
  const button = form?.querySelector<HTMLButtonElement>('button[type="submit"]');
  if (form && button && !button.disabled) form.requestSubmit(button);
}

const LIGHT_QUERY = "(prefers-color-scheme: light)";
const hasMatchMedia = () => typeof window.matchMedia === "function";
const systemLight = () => hasMatchMedia() && window.matchMedia(LIGHT_QUERY).matches;
function subscribeSystem(listener: () => void) {
  if (!hasMatchMedia()) return () => {};
  const query = window.matchMedia(LIGHT_QUERY);
  query.addEventListener("change", listener);
  return () => query.removeEventListener("change", listener);
}

// matchMedia 不存在（舊瀏覽器、jsdom）時「跟隨系統」解析為深色。
export function useResolvedTheme(theme: UiPreferences["theme"]): "light" | "dark" {
  const light = useSyncExternalStore(theme === "system" ? subscribeSystem : subscribeNothing, systemLight);
  return theme === "system" ? light ? "light" : "dark" : theme;
}
function subscribeNothing() { return () => {}; }
