import { useEffect, useRef } from "react";
import { KEYS } from "./shortcuts";

export default function ShortcutHelp({ sendKey, onClose }: { sendKey: "enter" | "ctrl-enter"; onClose: () => void }) {
  const close = useRef<HTMLButtonElement>(null);
  useEffect(() => { close.current?.focus(); }, []);
  const rows: [string, string][] = [
    ...Object.values(KEYS).map((k) => [k.keys, k.label] as [string, string]),
    [sendKey === "enter" ? "Enter" : "Ctrl／⌘＋Enter", "送出訊息（可在對話設定改）"],
    ["Esc", "關閉對話框、取消改名或刪除"],
  ];
  return <div className="risk-dialog-backdrop" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
    <div role="dialog" aria-modal="true" aria-label="鍵盤快捷鍵" className="panel shortcut-help" onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); onClose(); } }}>
      <div className="risk-dialog-head"><h2>鍵盤快捷鍵</h2><button ref={close} type="button" className="secondary" onClick={onClose}>關閉</button></div>
      <dl className="shortcut-list">{rows.map(([keys, label]) => <div key={keys}><dt><kbd>{keys}</kbd></dt><dd>{label}</dd></div>)}</dl>
    </div>
  </div>;
}
