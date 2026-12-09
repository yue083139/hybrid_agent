// 人工審閱出境：只呈現 gateway 回傳的標示並送出使用者的標記與確認，不做任何判定（ADR-0001 決策 2）。
import { useState, type MouseEvent } from "react";
import { CATEGORIES, errorText, jsonBody, parseRule, REASONS, request, type ChatResponse, type Highlight, type Mark, type MarkAction, type Override, type OverrideMode, type Span } from "./api";
import { HighlightButton, LIST_NAMES, SOURCE_NAMES, type Kind, type Source } from "./HighlightCard";

export const CREDENTIAL_PHRASE = "我確認送出憑證";
const ACTION_NAMES: Record<MarkAction, string> = { MASK: "遮罩", BLOCK: "標為高危", ALLOW: "放行" };
const RULE_LIST: Record<MarkAction, "mask" | "deny" | "allow"> = { MASK: "mask", BLOCK: "deny", ALLOW: "allow" };
const RANK: Record<Kind, number> = { block: 3, mask: 2, allow: 1 };
export const LEGEND = "紅色＝高危（被擋，可選擇怎麼送）、黃色＝遮罩後送出、綠色＝放行";
export const MARK_HINT = "選取文字標記：紅色標為高危（整則會被擋，再由你選擇怎麼送）、黃色遮罩後出境、綠色放行。";
type Paint = { kind: Kind; source: Source } | null;

// 正規形式與 gateway risk.content_digest 一致：訊息 UTF-8、換行、依 (start,end,action) 排序的緊湊 JSON。
export async function contentDigest(message: string, marks: Mark[]): Promise<string> {
  const ordered = [...marks].sort((a, b) => a.start - b.start || a.end - b.end || (a.action < b.action ? -1 : a.action > b.action ? 1 : 0));
  const body = JSON.stringify(ordered.map((m) => ({ start: m.start, end: m.end, action: m.action })));
  const bytes = new TextEncoder().encode(message + "\n" + body);
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), (b) => b.toString(16).padStart(2, "0")).join("");
}

function kinds(length: number, highlights: Highlight[], spans: Span[], marks: Mark[]): Paint[] {
  const out: Paint[] = Array.from({ length }, () => null);
  const paint = (start: number, end: number, kind: Kind, source: Source, force = false) => {
    for (let i = Math.max(0, start); i < Math.min(length, end); i++) {
      const current = out[i];
      if (force || !current || RANK[kind] > RANK[current.kind]) out[i] = { kind, source };
    }
  };
  if (highlights.length) highlights.forEach((h) => paint(h.start, h.end, h.kind.toLowerCase() as Kind, h.source));
  else spans.forEach((s) => paint(s.start, s.end, "mask", "SPAN"));
  // 使用者剛改的標記蓋過 gateway 標示，讓改色立即可見；實際效果以重新送出後的判定為準。
  marks.forEach((m) => paint(m.start, m.end, m.action.toLowerCase() as Kind, "MARK", true));
  return out;
}

function offsetOf(root: HTMLElement, node: Node | null, units: number): number | null {
  const element = node instanceof HTMLElement ? node : node?.parentElement;
  const run = element?.closest<HTMLElement>("[data-start]");
  if (!run || !root.contains(run)) return null;
  const text = node && node.nodeType === Node.TEXT_NODE ? (node.textContent ?? "").slice(0, units) : "";
  return Number(run.dataset.start) + Array.from(text).length;
}

export function MarkEditor({ text, highlights, spans, marks, onChange, onRunChange, history }: {
  text: string; highlights: Highlight[]; spans: Span[]; marks: Mark[]; onChange?: (marks: Mark[]) => void;
  onRunChange?: (marks: Mark[]) => void; history?: boolean;
}) {
  const [selection, setSelection] = useState<{ start: number; end: number } | null>(null);
  const chars = Array.from(text);
  const painted = kinds(chars.length, highlights, spans, marks);
  const runs: { start: number; end: number; paint: Paint }[] = [];
  painted.forEach((paint, i) => {
    const last = runs.at(-1);
    if (last && last.paint?.kind === paint?.kind && last.paint?.source === paint?.source) last.end = i + 1;
    else runs.push({ start: i, end: i + 1, paint });
  });
  const recolor = onChange ?? onRunChange;
  function pick(event: MouseEvent<HTMLDivElement>) {
    if (!onChange) return;
    const root = event.currentTarget;
    const current = window.getSelection();
    if (current && !current.isCollapsed && current.rangeCount) {
      const range = current.getRangeAt(0);
      const a = offsetOf(root, range.startContainer, range.startOffset);
      const b = offsetOf(root, range.endContainer, range.endOffset);
      if (a !== null && b !== null && a !== b) setSelection({ start: Math.min(a, b), end: Math.max(a, b) });
    }
  }
  function apply(range: { start: number; end: number } | null, action: MarkAction | null) {
    if (!range || !recolor) return;
    const kept = marks.filter((m) => !(m.start < range.end && range.start < m.end));
    const next = action ? [...kept, { ...range, action }] : kept;
    recolor(next.sort((a, b) => a.start - b.start));
    setSelection(null);
    window.getSelection()?.removeAllRanges();
  }
  return <>
    <div className={`message${onChange ? " markable" : ""}`} aria-label="標記原文" onMouseUp={pick}>
      {runs.map((run) => {
        const value = chars.slice(run.start, run.end).join("");
        return run.paint
          ? <HighlightButton key={run.start} start={run.start} end={run.end} kind={run.paint.kind} source={run.paint.source} history={history}
            onRecolor={recolor && ((action) => apply({ start: run.start, end: run.end }, action))}>{value}</HighlightButton>
          : <span key={run.start} data-start={run.start}>{value}</span>;
      })}
    </div>
    {selection && onChange && <div role="toolbar" aria-label="標記工具列" className="mark-toolbar">
      <span className="muted">已選取「{chars.slice(selection.start, selection.end).join("")}」</span>
      {(["MASK", "BLOCK", "ALLOW"] as const).map((action) => <button key={action} type="button" className={`secondary mark-${action.toLowerCase()}`} onClick={() => apply(selection, action)}>{ACTION_NAMES[action]}</button>)}
      <button type="button" className="secondary" onClick={() => apply(selection, null)}>清除</button>
      <button type="button" className="secondary" onClick={() => setSelection(null)}>取消</button>
    </div>}
  </>;
}

function SaveRule({ text, action }: { text: string; action: MarkAction }) {
  const [state, setState] = useState<"idle" | "busy" | "saved">("idle");
  const [error, setError] = useState("");
  const list = RULE_LIST[action];
  async function save() {
    setState("busy"); setError("");
    try { parseRule(await request("/v1/rules", jsonBody("POST", { list, text }))); setState("saved"); }
    catch (e) { setError(errorText(e)); setState("idle"); }
  }
  return <li>
    <span className={`hl-${action.toLowerCase()}`}>{text}</span>（{ACTION_NAMES[action]}）
    {state === "saved" ? <span role="status">已存成規則</span>
      : <button type="button" className="secondary" disabled={state === "busy"} aria-label={`將「${text}」存成${LIST_NAMES[list]}`} onClick={() => void save()}>存成規則</button>}
    {error && <span role="alert">{error}</span>}
  </li>;
}

export interface Review {
  judgedMarks: Mark[];
  unsentTurns?: number;
  disabled?: boolean;
  // 此輪目標已停用時的提示；只擋會再送往該雲端的按鈕，本機處理不受影響（provider-controls D7）。
  cloudBlocked?: string;
  onResend: (marks: Mark[], override?: Override) => Promise<void> | void;
  onLocal?: () => Promise<void> | void;
}

const RAW_EXCLUDED = new Set<Source>(["CREDENTIAL", "HISTORY", "RULES"]);
// 提醒集合與 design D3「提醒集合」同源：只比對 gateway 回傳的 reason_code，不自行判定。
// LOCAL_UNAVAILABLE 是本地回答失敗後改寫的原因碼，原原因不可得，保守視為提醒。
export const SHORT_CIRCUIT_REASONS: readonly string[] = ["CREDENTIAL", "USER_BLOCK", "PROMPT_INJECTION", "INPUT_TOO_LONG", "SEMANTIC_RULE", "RULES_UNAVAILABLE", "LOCAL_UNAVAILABLE"];
export const MODEL_FAILURE_REASONS: readonly string[] = ["CLASSIFIER_UNAVAILABLE", "CLASSIFIER_INVALID_OUTPUT", "CLASSIFIER_TRUNCATED", "UNMATCHED"];

export function ReviewActions({ message, result, review }: { message: string; result: ChatResponse; review: Review }) {
  const [marks, setMarks] = useState<Mark[]>(review.judgedMarks);
  const [open, setOpen] = useState<OverrideMode | null>(null);
  const [phrase, setPhrase] = useState("");
  const chars = Array.from(message);
  const changed = JSON.stringify(marks) !== JSON.stringify(review.judgedMarks);
  const credential = result.categories.includes("CREDENTIAL");
  const whole = result.highlights.some((h) => h.kind === "BLOCK" && h.source !== "HISTORY" && h.start === 0 && h.end >= chars.length);
  const unjudged = result.highlights.some((h) => h.source === "UNJUDGED");
  const history = result.highlights.some((h) => h.source === "HISTORY");
  const canChoose = result.level === "HIGH_RISK" && result.requested_provider !== "ollama";
  const localBlocked = result.route === "LOCAL" && result.answer !== null ? "已由本機回答"
    : result.reason_code === "LOCAL_UNAVAILABLE" ? "本機模型目前無法回答" : "";
  // 本地回答失敗時原因碼會被改寫為 LOCAL_UNAVAILABLE，名單警示改看 gateway 的 RULES 標示。
  const rulesUnavailable = result.reason_code === "RULES_UNAVAILABLE" || result.highlights.some((h) => h.source === "RULES");
  const raw = new Map<Source, number>();
  result.highlights.filter((h) => h.kind !== "ALLOW" && !RAW_EXCLUDED.has(h.source)).forEach((h) => raw.set(h.source, (raw.get(h.source) ?? 0) + 1));
  async function confirm(mode: OverrideMode) {
    const override: Override = {
      mode,
      content_sha256: await contentDigest(message, review.judgedMarks),
      acknowledged_reason: result.reason_code,
      acknowledged_categories: result.categories,
      ...(credential ? { credential_phrase: phrase } : {}),
    };
    setOpen(null); setPhrase("");
    await review.onResend(review.judgedMarks, override);
  }
  const shortCircuit = SHORT_CIRCUIT_REASONS.includes(result.reason_code);
  const modelFailed = MODEL_FAILURE_REASONS.includes(result.reason_code);
  function replace() {
    if (credential || whole || unjudged || shortCircuit || modelFailed) setOpen("MASK_ALL");
    else void confirm("MASK_ALL");
  }
  const blocked = review.disabled || changed || Boolean(review.cloudBlocked);
  const hint = review.cloudBlocked || (changed ? "標記已變更，請先依標記重新送出" : undefined);
  return <>
    <MarkEditor text={message} highlights={result.highlights} spans={result.spans} marks={marks} onChange={setMarks} />
    <p className="muted">{LEGEND}。選取文字或點標示可改色。</p>
    {marks.length > 0 && <ul className="mark-list" aria-label="你的標記">
      {marks.map((m) => <SaveRule key={`${m.start}-${m.end}-${m.action}`} text={chars.slice(m.start, m.end).join("")} action={m.action} />)}
    </ul>}
    <div className="actions review-actions">
      {canChoose && <>
        <button type="button" className="primary" disabled={blocked} title={hint} onClick={replace}>自動替換為占位符後送出</button>
        <button type="button" className="secondary" disabled={review.disabled || changed || Boolean(localBlocked) || !review.onLocal} title={localBlocked || (changed ? "標記已變更，請先依標記重新送出" : undefined)} onClick={() => void review.onLocal?.()}>本機處理</button>
        <button type="button" className="danger" disabled={blocked} title={hint} onClick={() => setOpen("RAW")}>原文照送（憑證仍遮罩）</button>
      </>}
      {canChoose && localBlocked && <span className="muted">{localBlocked}</span>}
      <button type="button" className="secondary" disabled={!changed || review.disabled || Boolean(review.cloudBlocked)} title={review.cloudBlocked} onClick={() => void review.onResend(marks)}>依標記重新送出</button>
    </div>
    {review.cloudBlocked && <p role="alert">{review.cloudBlocked}</p>}
    {/* 外層「編輯風險」彈窗才是模態；Esc 先關這層並停止冒泡，片語保留（workspace-sidebars 決策 5）。 */}
    {open && <div role="dialog" aria-label="確認送出" className="panel review-dialog" onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setOpen(null); } }}>
      <h3>{open === "RAW" ? "原文照送（憑證仍遮罩）" : "自動替換為占位符後送出"}</h3>
      <p>判定原因：{REASONS[result.reason_code]}</p>
      <p>命中類別：{result.categories.filter((c) => c !== "NONE").map((c) => CATEGORIES[c]).join("、") || "無"}</p>
      {open === "RAW" ? <>
        <p>以下標示會以原文送出：{[...raw].map(([source, count]) => `${SOURCE_NAMES[source]} ${count} 處`).join("、") || "無"}</p>
        <p>會遮罩的只有系統認得的憑證；回答在本機還原。</p>
        {history && <p role="alert">先前輪次的高危內容也會以原文送出</p>}
      </> : <>
        <p>紅色、黃色、個資與憑證片段都會替換為占位符送出，回答在本機還原。</p>
        {whole && <p>整則將以占位符送出</p>}
        {unjudged && <p>本地模型未判定的部分也會替換為占位符</p>}
        {shortCircuit && <p role="alert">本地模型沒有判定其餘文字，未標示的部分以原文送出</p>}
        {modelFailed && <p>本地模型沒有完成判定，占位符來自「模型沒判成」而非「模型判高危」</p>}
      </>}
      {rulesUnavailable && <p role="alert">名單無法讀取，這次不會套用你的遮罩名單與黑名單</p>}
      {(review.unsentTurns ?? 0) > 0 && <p>先前未出境的 {review.unsentTurns} 輪不會一起送出</p>}
      {credential && <>
        <p role="alert">系統只能遮住它認得的憑證格式，其餘形狀會以原文送出。</p>
        <label>確認詞：請逐字輸入「{CREDENTIAL_PHRASE}」<input value={phrase} onChange={(e) => setPhrase(e.target.value)} autoComplete="off" spellCheck={false} /></label>
      </>}
      <div className="actions">
        <button type="button" className="danger" disabled={credential && phrase !== CREDENTIAL_PHRASE} onClick={() => void confirm(open)}>確認送出</button>
        <button type="button" className="secondary" onClick={() => { setOpen(null); setPhrase(""); }}>取消</button>
      </div>
    </div>}
  </>;
}
