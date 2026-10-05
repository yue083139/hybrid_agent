import { useState } from "react";
import { errorText, jsonBody, parseChat, request, type ChatResponse } from "./api";
import ChatResult from "./ChatResult";
import SettingsPage from "./SettingsPage";
import "./App.css";

type Page = "chat" | "settings";

const PAGES: { id: Page; label: string }[] = [
  { id: "chat", label: "對話" },
  { id: "settings", label: "設定" },
];

export default function App() {
  const [page, setPage] = useState<Page>("chat");
  const [message, setMessage] = useState("");
  const [model, setModel] = useState("qwen3:14b");
  const [entries, setEntries] = useState<{ message: string; result?: ChatResponse; error?: string }[]>([]);
  const [busy, setBusy] = useState(false);
  async function send() {
    if (busy || !message.trim()) return;
    const text = message;
    const index = entries.length;
    setMessage("");
    setBusy(true);
    setEntries((previous) => [...previous, { message: text }]);
    try {
      const result = parseChat(await request("/v1/chat", jsonBody("POST", { message: text, target: { provider: "ollama", model } })));
      setEntries((previous) => previous.map((entry, i) => i === index ? { message: text, result } : entry));
    } catch (e) {
      setEntries((previous) => previous.map((entry, i) => i === index ? { message: text, error: errorText(e) } : entry));
    } finally { setBusy(false); }
  }
  return (
    <div className="app-shell">
      <header><div className="brand">hybrid_agent <span>本機優先</span></div><p>每則訊息的風險與去向，都看得見。</p></header>
      <nav aria-label="主選單">
        {PAGES.map((p) => (
          <button key={p.id} type="button" aria-pressed={page === p.id} onClick={() => setPage(p.id)}>
            {p.label}
          </button>
        ))}
      </nav>
      <main>
        <h1>{PAGES.find((p) => p.id === page)!.label}</h1>
        {page === "settings" ? <SettingsPage /> : <>
          <p className="muted">對話只留在這個分頁，重新整理即清空。</p>
          <div className="conversation" aria-label="對話紀錄" aria-live="polite">
            {entries.length === 0 && <div className="empty-state"><h2>從一則訊息開始</h2><p>送出後會顯示 gateway 的風險判定與實際路由。</p></div>}
            {entries.map((entry, i) => <article className="panel" key={i} aria-label={`第 ${i + 1} 則訊息`}>
              <h2>你</h2>
              {entry.result ? <ChatResult message={entry.message} result={entry.result} /> : <><p className="message">{entry.message}</p>{entry.error ? <p role="alert">{entry.error}</p> : <p role="status">正在等待 gateway…</p>}</>}
            </article>)}
          </div>
          <form className="composer panel" onSubmit={(e) => { e.preventDefault(); void send(); }}>
            <div className="model-controls"><label>供應商<select disabled={busy} defaultValue="ollama"><option value="ollama">Ollama（本地）</option></select></label>
              <label>模型 ID<input value={model} onChange={(e) => setModel(e.target.value)} pattern="[A-Za-z0-9._:\-]{1,128}" required disabled={busy} /></label></div>
            <label htmlFor="message">訊息</label>
            <textarea id="message" value={message} onChange={(e) => setMessage(e.target.value)} rows={4} disabled={busy} required placeholder="輸入想詢問的內容…" />
            <div className="actions"><span className="muted">目前提供本地模型</span><button type="submit" disabled={busy || !message.trim()}>{busy ? "處理中…" : "送出訊息"}</button></div>
          </form>
        </>}
      </main>
    </div>
  );
}
