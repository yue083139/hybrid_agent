import { useEffect, useState } from "react";
import { errorText, InstructionsNotSet, INSTRUCTIONS_LIMIT, jsonBody, parseInstructions, REASONS, request, type CustomInstructions } from "./api";

// custom-instructions D11：指示只存在 gateway 加密金鑰庫與本元件記憶體，不寫入瀏覽器儲存。
export function verdictText(saved: CustomInstructions): string {
  if (!saved.enabled) return "已停用，不會附帶";
  const verdict = saved.verdict;
  if (!verdict) return "尚未判定；下一則訊息送出時會先判定，未通過就不附帶";
  if (verdict.level === "SAFE") return "會附帶";
  if (verdict.level === "SENSITIVE") return "遮罩後附帶";
  return `不會附帶（雲端與本機回答皆不使用）：${REASONS[verdict.reason_code]}`;
}

export default function CustomInstructionsSection() {
  const [saved, setSaved] = useState<CustomInstructions | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [text, setText] = useState("");
  const [enabled, setEnabled] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let active = true;
    void request("/v1/custom-instructions").then(parseInstructions).then((value) => {
      if (!active) return;
      setSaved(value); setText(value.text); setEnabled(value.enabled); setLoaded(true); setError("");
    }).catch((e: unknown) => {
      if (!active) return;
      if (e instanceof InstructionsNotSet) { setSaved(null); setLoaded(true); setError(""); }
      else setError(errorText(e));
    });
    return () => { active = false; };
  }, [reload]);
  const length = Array.from(text).length;
  const valid = text.trim().length > 0 && length <= INSTRUCTIONS_LIMIT;
  async function save() {
    if (busy || !valid) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const value = parseInstructions(await request("/v1/custom-instructions", jsonBody("PUT", { text, enabled })));
      setSaved(value); setText(value.text); setEnabled(value.enabled); setMessage("已儲存");
    } catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }
  async function remove() {
    if (busy) return;
    setBusy(true); setError(""); setMessage("");
    try { await request("/v1/custom-instructions", { method: "DELETE" }); setSaved(null); setText(""); setEnabled(true); setMessage("已刪除"); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }
  return <section className="panel settings-group" aria-label="自訂指示">
    <h2>自訂指示</h2>
    <p className="muted">指示加密保存在本機，每則訊息送出前先判定：安全就附帶、敏感就遮罩後附帶、高危或無法判定就不附帶（雲端與本機回答都不使用）。指示會以系統訊息送給模型，請勿放入機密。</p>
    {!loaded && !error && <p role="status">正在載入自訂指示…</p>}
    {error && !loaded && <><p role="alert">{error}</p><button type="button" className="secondary" onClick={() => setReload((n) => n + 1)}>重新載入自訂指示</button></>}
    {loaded && <form onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <label htmlFor="custom-instructions">希望模型怎麼回答</label>
      <textarea id="custom-instructions" value={text} onChange={(e) => setText(e.target.value)} rows={6} disabled={busy} spellCheck={false} />
      <p className={length > INSTRUCTIONS_LIMIT ? "error-text" : "muted"} aria-live="polite">{length}／{INSTRUCTIONS_LIMIT}</p>
      <label className="switch"><input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} disabled={busy} /><span>啟用</span></label>
      <div className="actions">
        <button type="submit" disabled={busy || !valid}>{busy ? "處理中…" : "儲存自訂指示"}</button>
        <button type="button" className="secondary" disabled={busy || !saved} onClick={() => void remove()}>刪除自訂指示</button>
      </div>
      {saved && <p data-testid="instructions-verdict">判定：{verdictText(saved)}</p>}
      {message && <p role="status">{message}</p>}
      {error && <p role="alert">{error}</p>}
    </form>}
  </section>;
}
