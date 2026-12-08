// 人工審閱出境：只呈現 gateway 回傳的標示並送出使用者的標記與確認，不做任何判定（ADR-0001 決策 2）。
import { useState, type MouseEvent } from "react";
import { CATEGORIES, errorText, jsonBody, parseRule, REASONS, request, type ChatResponse, type Highlight, type Mark, type MarkAction, type Override, type Span } from "./api";

export const CREDENTIAL_PHRASE = "我確認送出憑證";
const ACTION_NAMES: Record<MarkAction, string> = { MASK: "遮罩", BLOCK: "不出境", ALLOW: "放行" };
const RULE_LIST: Record<MarkAction, "mask" | "deny" | "allow"> = { MASK: "mask", BLOCK: "deny", ALLOW: "allow" };
type Kind = "block" | "mask" | "allow" | null;
const RANK: Record<string, number> = { block: 3, mask: 2, allow: 1 };

// 正規形式與 gateway risk.content_digest 一致：訊息 UTF-8、換行、依 (start,end,action) 排序的緊湊 JSON。
export async function contentDigest(message: string, marks: Mark[]): Promise<string> {
  const ordered = [...marks].sort((a, b) => a.start - b.start || a.end - b.end || (a.action < b.action ? -1 : a.action > b.action ? 1 : 0));
  const body = JSON.stringify(ordered.map((m) => ({ start: m.start, end: m.end, action: m.action })));
  const bytes = new TextEncoder().encode(message + "\n" + body);
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, "0")).join("");
}

function kinds(length: number, highlights: Highlight[], spans: Span[], marks: Mark[]): Kind[] {
  const out: Kind[] = Array.from({ length }, () => null);
  const paint = (start: number, end: number, kind: Exclude<Kind, null>, force = false) => {
    for (let i = Math.max(0, start); i < Math.min(length, end); i++) {
      if (force || !out[i] || RANK[kind] > RANK[out[i]!]) out[i] = kind;
    }
  };
  if (highlights.length) highlights.forEach((h) => paint(h.start, h.end, h.kind.toLowerCase() as Exclude<Kind, null>));
  else spans.forEach((s) => paint(s.start, s.end, "mask"));
  // 使用者剛改的標記蓋過 gateway 標示，讓改色立即可見；實際效果以重新送出後的判定為準。
  marks.forEach((m) => paint(m.start, m.end, m.action.toLowerCase() as Exclude<Kind, null>, true));
  return out;
}

function offsetOf(root: HTMLElement, node: Node | null, units: number): number | null {
  const element = node instanceof HTMLElement ? node : node?.parentElement;
  const run = element?.closest<HTMLElement>("[data-start]");
  if (!run || !root.contains(run)) return null;
  const text = node && node.nodeType === Node.TEXT_NODE ? (node.textContent ?? "").slice(0, units) : "";
  return Number(run.dataset.start) + Array.from(text).length;
}

export function MarkEditor({ text, highlights, spans, marks, onChange }: {
  text: string; highlights: Highlight[]; spans: Span[]; marks: Mark[]; onChange?: (marks: Mark[]) => void;
}) {
  const [selection, setSelection] = useState<{ start: number; end: number } | null>(null);
  const chars = Array.from(text);
  const painted = kinds(chars.length, highlights, spans, marks);
  const runs: { start: number; end: number; kind: Kind }[] = [];
  painted.forEach((kind, i) => {
    const last = runs.at(-1);
    if (last && last.kind === kind) last.end = i + 1;
    else runs.push({ start: i, end: i + 1, kind });
  });
  function pick(event: MouseEvent<HTMLParagraphElement>) {
    if (!onChange) return;
    const root = event.currentTarget;
    const current = window.getSelection();
    if (current && !current.isCollapsed && current.rangeCount) {
      const range = current.getRangeAt(0);
      const a = offsetOf(root, range.startContainer, range.startOffset);
      const b = offsetOf(root, range.endContainer, range.endOffset);
      if (a !== null && b !== null && a !== b) setSelection({ start: Math.min(a, b), end: Math.max(a, b) });
      return;
    }
    // 點一下系統的紅標或黃標即選取整段，方便直接改色。
    const run = (event.target as HTMLElement).closest<HTMLElement>("mark[data-start]");
    if (run && root.contains(run)) setSelection({ start: Number(run.dataset.start), end: Number(run.dataset.end) });
  }
  function apply(action: MarkAction | null) {
    if (!selection || !onChange) return;
    const kept = marks.filter((m) => !(m.start < selection.end && selection.start < m.end));
    const next = action ? [...kept, { ...selection, action }] : kept;
    onChange(next.sort((a, b) => a.start - b.start));
    setSelection(null);
    window.getSelection()?.removeAllRanges();
  }
  return <>
    <p className={`message${onChange ? " markable" : ""}`} aria-label="標記原文" onMouseUp={pick}>
      {runs.map((run) => {
        const value = chars.slice(run.start, run.end).join("");
        return run.kind
          ? <mark key={run.start} className={`hl-${run.kind}`} data-start={run.start} data-end={run.end} title={{ block: "不出境", mask: "遮罩後出境", allow: "放行" }[run.kind]}>{value}</mark>
          : <span key={run.start} data-start={run.start}>{value}</span>;
      })}
    </p>
    {selection && onChange && <div role="toolbar" aria-label="標記工具列" className="mark-toolbar">
      <span className="muted">已選取「{chars.slice(selection.start, selection.end).join("")}」</span>
      {(["MASK", "BLOCK", "ALLOW"] as const).map((action) => <button key={action} type="button" className={`secondary mark-${action.toLowerCase()}`} onClick={() => apply(action)}>{ACTION_NAMES[action]}</button>)}
      <button type="button" className="secondary" onClick={() => apply(null)}>清除</button>
      <button type="button" className="secondary" onClick={() => setSelection(null)}>取消</button>
    </div>}
  </>;
}

function SaveRule({ text, action }: { text: string; action: MarkAction }) {
  const [state, setState] = useState<"idle" | "busy" | "saved">("idle");
  const [error, setError] = useState("");
  async function save() {
    setState("busy"); setError("");
    try { parseRule(await request("/v1/rules", jsonBody("POST", { list: RULE_LIST[action], text }))); setState("saved"); }
    catch (e) { setError(errorText(e)); setState("idle"); }
  }
  return <li>
    <span className={`hl-${action.toLowerCase()}`}>{text}</span>（{ACTION_NAMES[action]}）
    {state === "saved" ? <span role="status">已存成規則</span>
      : <button type="button" className="secondary" disabled={state === "busy"} aria-label={`將「${text}」存成${ACTION_NAMES[action]}規則`} onClick={() => void save()}>存成規則</button>}
    {error && <span role="alert">{error}</span>}
  </li>;
}

export interface Review {
  judgedMarks: Mark[];
  unsentTurns?: number;
  disabled?: boolean;
  onResend: (marks: Mark[], override?: Override) => Promise<void> | void;
}

export function ReviewActions({ message, result, review }: { message: string; result: ChatResponse; review: Review }) {
  const [marks, setMarks] = useState<Mark[]>(review.judgedMarks);
  const [open, setOpen] = useState(false);
  const [phrase, setPhrase] = useState("");
  const chars = Array.from(message);
  const changed = JSON.stringify(marks) !== JSON.stringify(review.judgedMarks);
  const credential = result.categories.includes("CREDENTIAL");
  const whole = result.highlights.some((h) => h.kind === "BLOCK" && h.start === 0 && h.end >= chars.length);
  const fragments = result.highlights.filter((h) => h.kind !== "ALLOW").length;
  const canOverride = result.level === "HIGH_RISK" && result.requested_provider !== "ollama";
  // 本地回答失敗時原因碼會被改寫為 LOCAL_UNAVAILABLE，名單警示改看 gateway 的 RULES 標示。
  const rulesUnavailable = result.reason_code === "RULES_UNAVAILABLE" || result.highlights.some((h) => h.source === "RULES");
  async function confirm() {
    const override: Override = {
      mode: "MASK_ALL",
      content_sha256: await contentDigest(message, review.judgedMarks),
      acknowledged_reason: result.reason_code,
      acknowledged_categories: result.categories,
      ...(credential ? { credential_phrase: phrase } : {}),
    };
    setOpen(false); setPhrase("");
    await review.onResend(review.judgedMarks, override);
  }
  return <>
    <MarkEditor text={message} highlights={result.highlights} spans={result.spans} marks={marks} onChange={setMarks} />
    <p className="muted">選取文字可改為遮罩、不出境或放行；紅色不出境、黃色遮罩後出境、綠色放行。</p>
    {marks.length > 0 && <ul className="mark-list" aria-label="你的標記">
      {marks.map((m) => <SaveRule key={`${m.start}-${m.end}-${m.action}`} text={chars.slice(m.start, m.end).join("")} action={m.action} />)}
    </ul>}
    <div className="actions">
      <button type="button" className="secondary" disabled={!changed || review.disabled} onClick={() => void review.onResend(marks)}>依標記重新送出</button>
      {canOverride && <button type="button" className="danger" disabled={review.disabled || changed} title={changed ? "標記已變更，請先依標記重新送出" : undefined} onClick={() => setOpen(true)}>仍要送出</button>}
    </div>
    {open && <div role="dialog" aria-modal="true" aria-label="確認送出" className="panel review-dialog">
      <h3>確認送出</h3>
      <p>判定原因：{REASONS[result.reason_code]}</p>
      <p>命中類別：{result.categories.filter((c) => c !== "NONE").map((c) => CATEGORIES[c]).join("、") || "無"}</p>
      <p>標示片段 {fragments} 處；系統認得的憑證、個資與紅色片段會以遮罩送出，回答在本機還原。</p>
      {rulesUnavailable && <p role="alert">名單無法讀取，這次不會套用你的遮罩與不出境名單</p>}
      {whole && <p>整則將以遮罩送出</p>}
      {(review.unsentTurns ?? 0) > 0 && <p>先前未出境的 {review.unsentTurns} 輪不會一起送出</p>}
      {credential && <>
        <p role="alert">系統只能遮住它認得的憑證格式，其餘形狀會以原文送出。</p>
        <label>確認詞：請逐字輸入「{CREDENTIAL_PHRASE}」<input value={phrase} onChange={(e) => setPhrase(e.target.value)} autoComplete="off" spellCheck={false} /></label>
      </>}
      <div className="actions">
        <button type="button" className="danger" disabled={credential && phrase !== CREDENTIAL_PHRASE} onClick={() => void confirm()}>確認送出</button>
        <button type="button" className="secondary" onClick={() => { setOpen(false); setPhrase(""); }}>取消</button>
      </div>
    </div>}
  </>;
}
