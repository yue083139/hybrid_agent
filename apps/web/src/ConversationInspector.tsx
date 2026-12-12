import { useState, type ReactNode } from "react";
import { openShortcutHelp } from "./shortcuts";
import { loadPreferences, useUiPreferences, type UiPreferences } from "./uiPreferences";

// workspace-sidebars 決策 2、9：對話頁與會話頁右側「對話設定」欄。
// 模型區由呼叫端傳入（狀態與處理函式不動）；偏好與設定頁共用同一介面偏好鍵。
// 收合只改本分頁狀態不寫偏好；初值依 inspectorOpen。
const SEND_KEYS: [UiPreferences["sendKey"], string][] = [["enter", "Enter 送出"], ["ctrl-enter", "Ctrl＋Enter 送出"]];
const TOGGLES: [keyof Pick<UiPreferences, "thinkingOpen" | "autoScroll" | "codeWrap">, string][] = [
  ["thinkingOpen", "本地思考預設展開"], ["autoScroll", "收到回答自動捲到底"], ["codeWrap", "程式碼區塊自動換行"],
];

export default function ConversationInspector({ id, children }: { id: string; children?: ReactNode }) {
  const [open, setOpen] = useState(() => loadPreferences().inspectorOpen);
  const [preferences, update] = useUiPreferences();
  return <aside className="inspector panel" aria-label="對話設定" data-collapsed={!open}>
    <div className="rail-head">
      <button type="button" className="secondary rail-toggle" aria-expanded={open} aria-controls={id}
        aria-label={open ? "收合對話設定欄" : "展開對話設定欄"} onClick={() => setOpen((value) => !value)}>{open ? "›" : "‹"}</button>
      {open && <h2>對話設定</h2>}
    </div>
    <div id={id} hidden={!open}>
      {children}
      <h3>介面偏好</h3>
      <label>送出鍵<select value={preferences.sendKey} onChange={(e) => update({ sendKey: e.target.value as UiPreferences["sendKey"] })}>{SEND_KEYS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      {TOGGLES.map(([field, label]) => <label className="switch" key={field}><input type="checkbox" checked={preferences[field]} onChange={(e) => update({ [field]: e.target.checked })} /><span>{label}</span></label>)}
      <button type="button" className="secondary shortcut-open" onClick={openShortcutHelp}>鍵盤快捷鍵（Ctrl／⌘＋/）</button>
    </div>
  </aside>;
}
