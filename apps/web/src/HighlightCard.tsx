// 標示懸停卡片（override-three-choices UI2、UI3）：只呈現 gateway 回傳的來源，改色與存成規則交給呼叫端與 /v1/rules。
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { errorText, jsonBody, parseRule, request, type Highlight, type MarkAction } from "./api";

export type Kind = "block" | "mask" | "allow";
export type Source = Highlight["source"] | "MARK" | "SPAN";
type List = "deny" | "mask" | "allow";

export const COLOR_NAMES: Record<Kind, string> = {
  block: "高危：可選替換後送出、本機處理或原文照送",
  mask: "送出時以占位符遮罩",
  allow: "放行",
};
export const SOURCE_NAMES: Record<Source, string> = {
  RULE: "規則（個資）", SEMANTIC: "語意規則", INJECTION: "注入特徵", DENY_LIST: "黑名單", MASK_LIST: "遮罩名單",
  ALLOW_LIST: "白名單", USER_MARK: "你的標記", MODEL_CHUNK: "本地模型判定", RULES: "名單無法讀取", HISTORY: "先前輪次",
  CREDENTIAL: "憑證", UNJUDGED: "模型未判定", MARK: "你的標記", SPAN: "規則（遮罩片段）",
};
export const LIST_NAMES: Record<List, string> = { deny: "黑名單（紅，高危）", mask: "遮罩名單（黃）", allow: "白名單（綠，放行）" };
const DEFAULT_LIST: Record<Kind, List> = { block: "deny", mask: "mask", allow: "allow" };
const RECOLOR: { action: MarkAction; label: string }[] = [
  { action: "BLOCK", label: "標為高危" }, { action: "MASK", label: "改黃（遮罩）" }, { action: "ALLOW", label: "改綠（放行）" },
];
export const HOVER_DELAY = 300;

function coarse(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(pointer: coarse)").matches;
}

export function HighlightButton({ start, end, kind, source, children, onRecolor, history }: {
  start: number; end: number; kind: Kind; source: Source; children: string;
  onRecolor?: (action: MarkAction | null) => void; history?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [pinned, setPinned] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const wrapper = useRef<HTMLSpanElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const drawer = coarse();
  const clear = () => { if (timer.current) clearTimeout(timer.current); timer.current = null; };
  const close = (focus = false) => { clear(); setOpen(false); setPinned(false); if (focus) button.current?.focus(); };
  useEffect(() => {
    if (!open) return;
    const outside = (event: MouseEvent) => { if (wrapper.current && !wrapper.current.contains(event.target as Node)) { setOpen(false); setPinned(false); } };
    document.addEventListener("mousedown", outside);
    return () => document.removeEventListener("mousedown", outside);
  }, [open]);
  useEffect(() => clear, []);
  // 拖曳選取範圍時卡片會擋住標記工具列：按住左鍵期間不開、按下即取消計時並收起未固定的卡片（edge-anchored-layout 決策 6）。
  const pressed = useRef(false);
  const pinnedRef = useRef(false);
  useEffect(() => { pinnedRef.current = pinned; }, [pinned]);
  useEffect(() => {
    const down = (event: MouseEvent) => {
      if (event.button !== 0) return;
      pressed.current = true; clear();
      // 按在卡片本身（改色、存規則、關閉）不能收起，否則按鈕在 click 前就被卸載。
      const target = event.target as Node;
      if (wrapper.current?.contains(target) && !button.current?.contains(target)) return;
      setOpen((value) => value && pinnedRef.current);
    };
    const up = (event: MouseEvent) => { if (event.button === 0) pressed.current = false; };
    document.addEventListener("mousedown", down, true);
    document.addEventListener("mouseup", up, true);
    return () => { document.removeEventListener("mousedown", down, true); document.removeEventListener("mouseup", up, true); };
  }, []);
  function keydown(event: KeyboardEvent) {
    if (event.key === "Escape" && open) { event.stopPropagation(); close(true); }
  }
  return <span ref={wrapper} className="hl-wrap" onKeyDown={keydown}
    onMouseEnter={(event) => { if (drawer || open || (event.buttons & 1)) return; pressed.current = false; clear(); timer.current = setTimeout(() => { if (!pressed.current) setOpen(true); }, HOVER_DELAY); }}
    onMouseLeave={() => { clear(); if (!pinned) setOpen(false); }}>
    <button ref={button} type="button" className={`hl hl-${kind}`} data-start={start} data-end={end} title={COLOR_NAMES[kind]}
      aria-expanded={open} onClick={() => { clear(); if (pinned) close(); else if (!window.getSelection()?.isCollapsed && window.getSelection()?.toString()) setOpen(false); else { setOpen(true); setPinned(true); } }}>{children}</button>
    {open && <HighlightCard word={children} kind={kind} source={source} drawer={drawer} history={history}
      onRecolor={onRecolor && ((action) => { onRecolor(action); close(); })} onClose={() => close(true)} />}
  </span>;
}

export function HighlightCard({ word, kind, source, drawer, history, onRecolor, onClose }: {
  word: string; kind: Kind; source: Source; drawer?: boolean; history?: boolean;
  onRecolor?: (action: MarkAction | null) => void; onClose: () => void;
}) {
  const credential = source === "CREDENTIAL";
  const [list, setList] = useState<List>(DEFAULT_LIST[kind]);
  const [state, setState] = useState<"idle" | "busy" | "saved">("idle");
  const [error, setError] = useState("");
  async function save() {
    setState("busy"); setError("");
    try { parseRule(await request("/v1/rules", jsonBody("POST", { list, text: word }))); setState("saved"); }
    catch (e) { setError(errorText(e)); setState("idle"); }
  }
  const body: ReactNode = <>
    <p className="hl-card-word">{word}</p>
    <p>顏色：<span className={`hl-swatch hl-${kind}`}>{COLOR_NAMES[kind]}</span></p>
    <p>來源：{SOURCE_NAMES[source]}</p>
    {credential && <p role="note">憑證不可放行</p>}
    {history && <p className="muted">只影響之後送出的上下文，已送出的內容不會收回</p>}
    {onRecolor && <div className="hl-card-actions" role="group" aria-label="改色">
      {RECOLOR.map(({ action, label }) => <button key={action} type="button" className="secondary hl-card-button"
        disabled={credential && action === "ALLOW"} onClick={() => onRecolor(action)}>{label}</button>)}
      <button type="button" className="secondary hl-card-button" onClick={() => onRecolor(null)}>清除</button>
    </div>}
    <div className="hl-card-actions">
      <label>存到
        <select aria-label="規則名單" value={list} onChange={(e) => setList(e.target.value as List)}>
          {(Object.keys(LIST_NAMES) as List[]).map((value) => <option key={value} value={value} disabled={credential && value === "allow"}>{LIST_NAMES[value]}</option>)}
        </select>
      </label>
      {state === "saved" ? <span role="status">已存成規則</span>
        : <button type="button" className="secondary hl-card-button" disabled={state === "busy" || (credential && list === "allow")}
          aria-label={`將「${word}」存成${LIST_NAMES[list]}`} onClick={() => void save()}>存成規則</button>}
      <button type="button" className="secondary hl-card-button" onClick={onClose}>關閉</button>
    </div>
    {error && <p role="alert">{error}</p>}
  </>;
  return <div role="dialog" aria-label={`「${word}」標示詳情`} className={drawer ? "hl-card hl-drawer" : "hl-card"}>{body}</div>;
}
