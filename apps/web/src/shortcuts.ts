import { useEffect, useRef } from "react";

export type Shortcut = { keys: string; label: string; match: (e: KeyboardEvent) => boolean; run: (e: KeyboardEvent) => void };

const mod = (e: KeyboardEvent) => e.ctrlKey || e.metaKey;
const editable = (target: EventTarget | null) =>
  target instanceof HTMLElement && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));

// 對標 ChatGPT／Claude.ai 的常用鍵；組字中（注音、倉頡選字）一律不觸發（chat-shortcuts 決策 1）。
export const KEYS = {
  newChat: { keys: "Ctrl／⌘＋Shift＋O", label: "新增會話", match: (e: KeyboardEvent) => mod(e) && e.shiftKey && e.key.toLowerCase() === "o" },
  search: { keys: "Ctrl／⌘＋K", label: "搜尋會話", match: (e: KeyboardEvent) => mod(e) && !e.shiftKey && e.key.toLowerCase() === "k" },
  focus: { keys: "/ 或 Shift＋Esc", label: "游標移到輸入框", match: (e: KeyboardEvent) => (e.key === "/" && !mod(e) && !e.altKey && !editable(e.target)) || (e.key === "Escape" && e.shiftKey) },
  help: { keys: "Ctrl／⌘＋/", label: "顯示快捷鍵", match: (e: KeyboardEvent) => mod(e) && e.key === "/" },
} as const;

export function useShortcuts(list: Shortcut[]) {
  const ref = useRef(list);
  useEffect(() => { ref.current = list; });
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.isComposing || e.keyCode === 229) return;
      // 模態框開著時背後內容不可互動：只放行說明面板開關，免得焦點跳到對話框背後（評審 m-1）。
      // RiskDialog 關閉時仍掛載、只藏在 hidden 祖先內，須排除，否則有回答就全鍵失效。
      const modal = [...document.querySelectorAll('[aria-modal="true"]')].some((el) => !el.closest("[hidden]"));
      const hit = ref.current.find((s) => s.match(e) && (!modal || s.match === KEYS.help.match));
      if (!hit) return;
      e.preventDefault();
      hit.run(e);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
}

export function focusComposer() {
  document.querySelector<HTMLTextAreaElement>("form.composer textarea:not([disabled])")?.focus();
}

// 說明面板由 App 持有；其他元件（對話設定欄的按鈕）經視窗事件開啟，免得層層傳 props。
export const HELP_EVENT = "hybrid-agent:shortcut-help";
export function openShortcutHelp() { window.dispatchEvent(new Event(HELP_EVENT)); }
