import { useEffect, useState } from "react";
import { errorText, jsonBody, parseChat, parseModels, PROVIDERS, PROVIDER_NAMES, request, type ChatResponse, type CloudProvider } from "./api";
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
  const [model, setModel] = useState("qwen3:4b");
  const [provider, setProvider] = useState<"ollama" | CloudProvider>("ollama");
  const [cloudModel, setCloudModel] = useState("");
  const [models, setModels] = useState<string[] | null>(null);
  const [modelError, setModelError] = useState("");
  const [modelReload, setModelReload] = useState(0);
  const [entries, setEntries] = useState<{ message: string; result?: ChatResponse; error?: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const targetModel = provider === "ollama" ? model : cloudModel;
  useEffect(() => {
    if (page !== "chat" || provider === "ollama") return;
    let active = true;
    void request(`/v1/providers/${provider}/models`).then((value) => parseModels(value, provider)).then((result) => {
      if (active) setModels(result.models.map((m) => m.id));
    }).catch((e: unknown) => { if (active) setModelError(errorText(e)); });
    return () => { active = false; };
  }, [provider, page, modelReload]);
  function reloadModels() {
    setModels(null); setModelError(""); setCloudModel(""); setModelReload((n) => n + 1);
  }
  async function send() {
    if (busy || !message.trim() || !targetModel) return;
    const text = message;
    const index = entries.length;
    setMessage("");
    setBusy(true);
    setEntries((previous) => [...previous, { message: text }]);
    try {
      const result = parseChat(await request("/v1/chat", jsonBody("POST", { message: text, target: { provider, model: targetModel } })));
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
          <button key={p.id} type="button" aria-pressed={page === p.id} onClick={() => { if (p.id !== page && p.id === "chat") { setModels(null); setModelError(""); setCloudModel(""); } setPage(p.id); }}>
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
            <div className="model-controls"><label>供應商<select disabled={busy} value={provider} onChange={(e) => { setProvider(e.target.value as "ollama" | CloudProvider); setModels(null); setModelError(""); setCloudModel(""); }}><option value="ollama">Ollama（本地）</option>{PROVIDERS.map((p) => <option key={p} value={p}>{PROVIDER_NAMES[p]}（雲端）</option>)}</select></label>
              {provider === "ollama" ? <label>模型 ID<input value={model} onChange={(e) => setModel(e.target.value)} pattern="[A-Za-z0-9._:\-]{1,128}" required disabled={busy} /></label> :
                <label>{PROVIDER_NAMES[provider]} 模型<select value={cloudModel} onChange={(e) => setCloudModel(e.target.value)} disabled={busy || !models?.length} required><option value="">請選擇模型</option>{models?.map((id) => <option key={id} value={id}>{id}</option>)}</select></label>}</div>
            {provider !== "ollama" && <div>
              {!models && !modelError && <p role="status">正在載入{PROVIDER_NAMES[provider]}模型…</p>}
              {modelError && <><p role="alert">{modelError}</p><button className="secondary" type="button" disabled={busy} onClick={() => setPage("settings")}>前往設定</button></>}
              {models?.length === 0 && <p>目前沒有可選模型，請確認{PROVIDER_NAMES[provider]}帳號權限。</p>}
              <p className="muted">清單可能含非文字模型；若無法回答，請改選其他模型。</p>
              <button className="secondary" type="button" disabled={busy} onClick={reloadModels}>重新載入模型</button>
            </div>}
            <label htmlFor="message">訊息</label>
            <textarea id="message" value={message} onChange={(e) => setMessage(e.target.value)} rows={4} disabled={busy} required placeholder="輸入想詢問的內容…" />
            <div className="actions"><span className="muted">{provider !== "ollama" ? "每則訊息先在本機判定風險" : "使用本地模型回答"}</span><button type="submit" disabled={busy || !message.trim() || !targetModel}>{busy ? "處理中…" : "送出訊息"}</button></div>
          </form>
        </>}
      </main>
    </div>
  );
}
