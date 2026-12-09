import { useEffect, useState } from "react";
import { errorText, jsonBody, parseExport, parsePurge, parseRetention, request, RETENTION_OPTIONS, type PurgeResult, type Retention, type RetentionDays } from "./api";

// history-data-controls：保留期限、刪除全部、匯出。只呈現 gateway 回傳欄位，不在前端判定內容。
const PURGE_PHRASE = "刪除全部";
const dayName = (days: RetentionDays) => days === null ? "不限" : `${days} 天`;
const SWEEP_NAMES = { never: "尚未執行", ok: "成功", failed: "失敗" } as const;

function purgeText(result: PurgeResult) {
  const leftovers = [
    !result.compacted && "本機日誌檔中的舊密文尚未清除，下次清掃重試",
    result.backups === "failed" && "受管備份未能刪除，請檢查資料目錄",
  ].filter(Boolean);
  return leftovers.length
    ? { ok: false, text: `已刪除 ${result.deleted} 個會話，但仍有殘留待清除：${leftovers.join("；")}` }
    : { ok: true, text: `已刪除 ${result.deleted} 個會話，已完全清除` };
}

function RetentionForm({ retention, onSaved }: { retention: Retention; onSaved: (r: Retention) => void }) {
  const [choice, setChoice] = useState<RetentionDays>(retention.retention_days);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  async function save() {
    setMessage(""); setError("");
    const current = retention.retention_days;
    const shortening = choice !== null && (current === null || choice < current);
    // 縮短會立即隱藏並刪除超期會話，必須先確認（spec 設定頁資料控制）。
    if (shortening && !window.confirm(`改為 ${dayName(choice)}後，最後一則訊息超過 ${choice} 天的會話會立即隱藏並刪除，且無法復原。確定要儲存？`)) return;
    setBusy(true);
    try {
      const body: Record<string, unknown> = { retention_days: choice, expected_revision: retention.revision };
      if (shortening) body.acknowledge_deletion = true;
      const saved = parseRetention(await request("/v1/conversations/retention", jsonBody("PUT", body)));
      setChoice(saved.retention_days); onSaved(saved); setMessage("已儲存");
    } catch (e) { setChoice(retention.retention_days); setError(errorText(e)); }
    finally { setBusy(false); }
  }
  const sweep = retention.last_sweep;
  return <>
    <label>會話保留期限
      <select value={choice === null ? "none" : String(choice)} disabled={busy} onChange={(e) => setChoice(e.target.value === "none" ? null : Number(e.target.value) as RetentionDays)}>
        {RETENTION_OPTIONS.map((days) => <option key={String(days)} value={days === null ? "none" : String(days)}>{dayName(days)}</option>)}
      </select>
    </label>
    <p className="muted">以會話最後一則訊息的時間起算；到期會話立即隱藏，並於啟動時與每小時刪除。受管備份另依 7 天政策清理，到期會話最多在備份中多留 7 天。</p>
    <button type="button" disabled={busy} onClick={() => void save()}>儲存保留期限</button>
    {sweep.status === "failed"
      ? <p role="alert">上次清掃失敗，到期會話仍保持隱藏；將於下次清掃重試</p>
      : <p className="muted">上次清掃：{SWEEP_NAMES[sweep.status]}{sweep.status === "ok" ? `，刪除 ${sweep.deleted} 個會話` : ""}</p>}
    {message && <p role="status">{message}</p>}
    {error && <p role="alert">{error}</p>}
  </>;
}

function PurgeForm() {
  const [open, setOpen] = useState(false);
  const [phrase, setPhrase] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);
  const [error, setError] = useState("");
  async function purge() {
    setBusy(true); setError(""); setResult(null);
    try {
      setResult(purgeText(parsePurge(await request("/v1/conversations/purge", jsonBody("POST", { confirmation: "DELETE_ALL_CONVERSATIONS" })))));
      setOpen(false); setPhrase("");
    } catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }
  return <>
    {!open && <button type="button" onClick={() => setOpen(true)}>刪除全部會話…</button>}
    {open && <fieldset aria-label="刪除全部會話" disabled={busy}>
      <legend>刪除全部會話</legend>
      <p>將永久刪除所有會話與受管備份，無法復原。進行中的雲端呼叫無法撤回，但回答完成後不會讓會話重新出現。</p>
      <p>金鑰庫、供應商金鑰、保留期限與其他設定不受影響。</p>
      <label>輸入「{PURGE_PHRASE}」以確認<input value={phrase} onChange={(e) => setPhrase(e.target.value)} autoComplete="off" /></label>
      <button type="button" disabled={phrase !== PURGE_PHRASE || busy} onClick={() => void purge()}>確認刪除全部</button>
      <button type="button" onClick={() => { setOpen(false); setPhrase(""); }}>取消</button>
    </fieldset>}
    {result && <p role={result.ok ? "status" : "alert"}>{result.text}</p>}
    {error && <p role="alert">{error}</p>}
  </>;
}

function ExportForm() {
  const [mode, setMode] = useState<"masked" | "original">("masked");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  async function run() {
    setMessage(""); setError("");
    if (mode === "original" && !window.confirm("含原文的匯出檔是未加密明文，包含遮罩前原文、還原後回答與本機思考，離開本工具後不受保護。確定要匯出？")) return;
    setBusy(true);
    try {
      const body = mode === "original" ? { mode, confirm_plaintext: true } : { mode };
      const data = parseExport(await request("/v1/conversations/export", jsonBody("POST", body)));
      // 只經記憶體 Blob 交給瀏覽器下載；不寫 localStorage／IndexedDB，也不經任何雲端。
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = `hybrid-agent-history-${data.exported_at.slice(0, 10).replaceAll("-", "")}-${data.mode}.json`;
      link.click();
      URL.revokeObjectURL(url);
      setMessage(`已匯出 ${data.conversations.length} 個會話`);
    } catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }
  return <>
    <fieldset disabled={busy}>
      <legend>匯出全部會話</legend>
      <div className="segmented">
        <label><input type="radio" name="export-mode" checked={mode === "masked"} onChange={() => setMode("masked")} /><span>遮罩版（預設）</span></label>
        <label><input type="radio" name="export-mode" checked={mode === "original"} onChange={() => setMode("original")} /><span>含原文（未加密明文）</span></label>
      </div>
      <p className="muted">遮罩版不含助手回答與本機思考，只含未遮罩直接出境的提問，並以已記錄的敏感片段替換為占位符。</p>
    </fieldset>
    <button type="button" disabled={busy} onClick={() => void run()}>匯出全部會話</button>
    {message && <p role="status">{message}</p>}
    {error && <p role="alert">{error}</p>}
  </>;
}

export default function DataControls() {
  const [retention, setRetention] = useState<Retention | null>(null);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let active = true;
    void request("/v1/conversations/retention").then(parseRetention).then((r) => { if (active) { setRetention(r); setError(""); } }).catch((e: unknown) => { if (active) setError(errorText(e)); });
    return () => { active = false; };
  }, [reload]);
  return <section className="panel settings-group" aria-label="資料控制">
    <h2>資料控制</h2>
    {retention && <RetentionForm retention={retention} onSaved={setRetention} />}
    {!retention && !error && <p role="status">正在載入保留期限…</p>}
    {error && <><p role="alert">{error}</p><button type="button" onClick={() => setReload((n) => n + 1)}>重新載入保留期限</button></>}
    <PurgeForm />
    <ExportForm />
  </section>;
}
