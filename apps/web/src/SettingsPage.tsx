import { useEffect, useState } from "react";
import { errorText, jsonBody, parseConnection, parseKey, parseKeys, parseRule, parseRules, parseSettings, PROVIDERS, PROVIDER_NAMES, request, RULE_LISTS, type KeyStatus, type Rule, type Settings } from "./api";
import { DEFAULT_PREFERENCES, savePreferences, useUiPreferences, type UiPreferences } from "./uiPreferences";

function KeyForm({ status }: { status: KeyStatus }) {
  const [current, setCurrent] = useState(status);
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [connection, setConnection] = useState("");
  const name = PROVIDER_NAMES[current.provider];
  async function change(method: "PUT" | "DELETE") {
    if (busy) return;
    const init = method === "PUT" ? jsonBody(method, { api_key: value }) : { method };
    setValue("");
    setBusy(true);
    setError("");
    setConnection("");
    try {
      const data = await request(`/v1/keys/${current.provider}`, init);
      const next = method === "PUT" ? parseKey(data) : { provider: current.provider, configured: false, last4: null, updated_at: null };
      if (next.provider !== current.provider) throw new Error();
      setCurrent(next);
    } catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }
  async function testConnection() {
    if (busy || !current.configured) return;
    setBusy(true); setError(""); setConnection("");
    try {
      parseConnection(await request(`/v1/providers/${current.provider}/test`, { method: "POST" }), current.provider);
      setConnection(`${name} 連線成功`);
    } catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }
  return <fieldset disabled={busy} className="key-card">
    <legend>{name}</legend>
    <p>{current.configured ? current.last4 ? `已設定・末四碼 ${current.last4}` : "已設定" : "未設定"}</p>
    <form onSubmit={(event) => { event.preventDefault(); void change("PUT"); }}>
      <label htmlFor={`key-${current.provider}`}>{name} API 金鑰</label>
      <input id={`key-${current.provider}`} type="password" autoComplete="off" spellCheck={false} value={value} onChange={(e) => setValue(e.target.value)} minLength={20} pattern="\S+" required />
      <div className="actions">
        <button type="submit" disabled={!value || busy}>{busy ? "處理中…" : "儲存金鑰"}</button>
        <button className="secondary" type="button" disabled={!current.configured || busy} onClick={() => void change("DELETE")}>刪除金鑰</button>
      </div>
    </form>
    <button className="secondary" type="button" disabled={!current.configured || busy} onClick={() => void testConnection()}>測試連線</button><p className="muted">驗證可讀取模型清單；實際回答權限仍以送出問題為準。</p>
    {connection && <p role="status">{connection}</p>}
    {error && <p role="alert">{error}</p>}
  </fieldset>;
}

const LIST_NAMES: Record<Rule["list"], string> = { allow: "放行（綠）", mask: "遮罩（黃）", deny: "不出境（紅）" };

function RulesSection() {
  const [rules, setRules] = useState<Rule[] | null>(null);
  const [list, setList] = useState<Rule["list"]>("mask");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let active = true;
    void request("/v1/rules").then(parseRules).then((r) => { if (active) { setRules(r); setError(""); } }).catch((e: unknown) => { if (active) setError(errorText(e)); });
    return () => { active = false; };
  }, [reload]);
  async function add() {
    if (busy || !text.trim()) return;
    setBusy(true); setError("");
    try { const rule = parseRule(await request("/v1/rules", jsonBody("POST", { list, text }))); setRules((previous) => [...(previous ?? []), rule]); setText(""); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }
  async function remove(rule: Rule) {
    setBusy(true); setError("");
    try { await request(`/v1/rules/${rule.id}`, { method: "DELETE" }); setRules((previous) => previous?.filter((r) => r.id !== rule.id) ?? null); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }
  return <section className="panel" aria-label="出境名單">
    <h2>出境名單</h2>
    <p className="muted">名單加密保存在本機、全域生效。不出境：命中即判高危；遮罩：命中片段以占位符出境；放行：命中片段不送偵測（憑證除外）。</p>
    {!rules && !error && <p role="status">正在載入名單…</p>}
    {error && <><p role="alert">{error}</p><button type="button" className="secondary" onClick={() => setReload((n) => n + 1)}>重新載入名單</button></>}
    {rules && RULE_LISTS.map((kind) => <div key={kind}>
      <h3>{LIST_NAMES[kind]}</h3>
      {rules.some((r) => r.list === kind) ? <ul>{rules.filter((r) => r.list === kind).map((r) => <li key={r.id}>
        <span>{r.text}</span><button type="button" className="secondary" disabled={busy} aria-label={`刪除「${r.text}」`} onClick={() => void remove(r)}>刪除</button>
      </li>)}</ul> : <p className="muted">尚無規則。</p>}
    </div>)}
    <form onSubmit={(e) => { e.preventDefault(); void add(); }}>
      <label>名單<select value={list} onChange={(e) => setList(e.target.value as Rule["list"])} disabled={busy}>{RULE_LISTS.map((kind) => <option key={kind} value={kind}>{LIST_NAMES[kind]}</option>)}</select></label>
      <label>字詞<input value={text} onChange={(e) => setText(e.target.value)} minLength={2} maxLength={200} required disabled={busy} /></label>
      <button type="submit" disabled={busy || Array.from(text.trim()).length < 2}>新增規則</button>
    </form>
  </section>;
}

const THEMES: [UiPreferences["theme"], string][] = [["system", "跟隨系統"], ["light", "淺色"], ["dark", "深色"]];
const FONT_SIZES: [UiPreferences["fontSize"], string][] = [["small", "小"], ["medium", "中"], ["large", "大"]];
const SEND_KEYS: [UiPreferences["sendKey"], string][] = [["enter", "Enter 送出"], ["ctrl-enter", "Ctrl＋Enter 送出"]];
const TOGGLES: [keyof Pick<UiPreferences, "thinkingOpen" | "autoScroll" | "codeWrap" | "sidebarOpen">, string][] = [
  ["thinkingOpen", "本地思考預設展開"], ["autoScroll", "收到回答自動捲到底"], ["codeWrap", "程式碼區塊自動換行"], ["sidebarOpen", "會話欄預設展開"],
];

function InterfaceSection() {
  const [preferences, update] = useUiPreferences();
  return <section className="panel" aria-label="介面">
    <h2>介面</h2>
    <p className="muted">只存在這個瀏覽器，立即生效；不含對話內容與金鑰。</p>
    <div className="preference-grid">
      <label>主題<select value={preferences.theme} onChange={(e) => update({ theme: e.target.value as UiPreferences["theme"] })}>{THEMES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>訊息字級<select value={preferences.fontSize} onChange={(e) => update({ fontSize: e.target.value as UiPreferences["fontSize"] })}>{FONT_SIZES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>送出鍵<select value={preferences.sendKey} onChange={(e) => update({ sendKey: e.target.value as UiPreferences["sendKey"] })}>{SEND_KEYS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
    </div>
    {TOGGLES.map(([field, label]) => <label className="toggle" key={field}><input type="checkbox" checked={preferences[field]} onChange={(e) => update({ [field]: e.target.checked })} />{label}</label>)}
    <p className="muted">輸入法選字時按 Enter 不會送出。</p>
    <button type="button" className="secondary" onClick={() => savePreferences(DEFAULT_PREFERENCES)}>還原預設</button>
  </section>;
}

export default function SettingsPage() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [keys, setKeys] = useState<KeyStatus[] | null>(null);
  const [settingsError, setSettingsError] = useState("");
  const [keysError, setKeysError] = useState("");
  const [reloadSettings, setReloadSettings] = useState(0);
  const [reloadKeys, setReloadKeys] = useState(0);
  useEffect(() => {
    let active = true;
    void request("/v1/settings").then(parseSettings).then((s) => { if (active) { setSettings(s); setSettingsError(""); } }).catch((e: unknown) => { if (active) setSettingsError(errorText(e)); });
    return () => { active = false; };
  }, [reloadSettings]);
  useEffect(() => {
    let active = true;
    void request("/v1/keys").then(parseKeys).then((s) => { if (active) { setKeys(s); setKeysError(""); } }).catch((e: unknown) => { if (active) setKeysError(errorText(e)); });
    return () => { active = false; };
  }, [reloadKeys]);
  return <>
    <section className="panel" aria-label="目前設定">
      <h2>目前設定</h2>
      <p className="muted">由 gateway 管理，這裡僅供查看。</p>
      {settings && <dl><dt>高危處置</dt><dd>{settings.high_risk_action === "LOCAL" ? "本地回答" : "拒絕請求"}</dd><dt>分類模型</dt><dd>{settings.classifier_model}</dd></dl>}
      {!settings && !settingsError && <p role="status">正在載入設定…</p>}
      {settingsError && <><p role="alert">{settingsError}</p><button type="button" onClick={() => setReloadSettings((n) => n + 1)}>重新載入設定</button></>}
    </section>
    <InterfaceSection />
    <section aria-label="供應商金鑰">
      <h2>供應商金鑰</h2>
      <p className="muted">金鑰送出後立即清空；只顯示 gateway 回傳的末四碼。</p>
      <details><summary>本機安全儲存設定</summary><p>API 金鑰以密文保存在本機，主密鑰由作業系統保管；服務重開後沿用原資料。</p><p>首次設定請先停止所有本機 gateway，確認會話 Redis 已啟動，再於專案目錄執行：</p><pre>uv run --project services/gateway python -m hybrid_gateway.storage_ops init</pre><p>已有舊金鑰庫時，先依 docs/secure-storage-operations.md 顯式移轉。金鑰不可用時保留原資料，不要刪除 OS 憑證或改存瀏覽器。</p></details>
      {!keys && !keysError && <p role="status">正在載入金鑰狀態…</p>}
      {keysError && <><p role="alert">{keysError}</p><button type="button" onClick={() => setReloadKeys((n) => n + 1)}>重新載入金鑰狀態</button></>}
      <div className="keys-grid">{keys && PROVIDERS.map((p) => <KeyForm key={`${reloadKeys}-${p}`} status={keys.find((k) => k.provider === p)!} />)}</div>
    </section>
    <RulesSection />
  </>;
}
