import { useEffect, useState } from "react";
import { ANSWER_LANGUAGES, errorText, jsonBody, parseAnswerLanguage, parseConnection, parseDeviceFit, parseKey, parseKeys, parseRule, parseRules, parseSettings, PROVIDERS, PROVIDER_NAMES, request, RULE_LISTS, type AnswerLanguage, type AnswerLanguageValue, type DeviceFit, type KeyStatus, type ProviderControls, type Rule, type Settings } from "./api";
import CustomInstructionsSection from "./CustomInstructions";
import DataControls from "./DataControls";
import { LIST_NAMES } from "./HighlightCard";
import { MAX_ALPHA, MIN_ALPHA, readHighlightAlpha, writeHighlightAlpha } from "./highlightPreferences";
import { ALL_DISABLED, UNAVAILABLE_HINT, useProviderControls } from "./providerControls";
import { askNotificationPermission, notificationState } from "./notify";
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

function ProviderControlsSection() {
  const { controls, failed, save } = useProviderControls();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function change(next: ProviderControls) {
    if (busy) return;
    setBusy(true); setError("");
    const message = await save(next);
    setError(message);
    setBusy(false);
  }
  const loaded = controls && !failed ? controls : null;
  return <section className="panel settings-group" aria-label="雲端供應商">
    <h2>雲端供應商</h2>
    {failed && <p role="alert">{UNAVAILABLE_HINT}；重新儲存一次即可恢復</p>}
    {!controls && <p role="status">正在讀取供應商設定…</p>}
    {controls && <fieldset disabled={busy}>
      <legend>啟用的雲端供應商</legend>
      {PROVIDERS.map((p) => <label className="switch" key={p}><input type="checkbox" checked={Boolean(loaded?.providers[p])}
        onChange={(e) => void change({ web_search: loaded?.web_search ?? false, providers: { ...(loaded?.providers ?? ALL_DISABLED.providers), [p]: e.target.checked } })} /><span>{PROVIDER_NAMES[p]}</span></label>)}
      <p className="muted">停用後不會送出任何請求到此供應商，金鑰保留；對之後送出的訊息生效。</p>
      <label className="switch"><input type="checkbox" checked={Boolean(loaded?.web_search)}
        onChange={(e) => void change({ providers: loaded?.providers ?? ALL_DISABLED.providers, web_search: e.target.checked })} /><span>連網搜尋</span></label>
      <p className="muted">開啟時雲端模型可能將（遮罩後的）問題送往其搜尋服務。</p>
    </fieldset>}
    {error && <p role="alert">{error}</p>}
  </section>;
}

function DisplaySection() {
  const [alpha, setAlpha] = useState(readHighlightAlpha);
  return <section className="panel settings-group" aria-label="顯示">
    <h2>顯示</h2>
    <label>標示濃淡 <output>{alpha}%</output>
      <input type="range" min={MIN_ALPHA} max={MAX_ALPHA} step={1} value={alpha} aria-label="標示濃淡"
        onChange={(e) => { const next = Number(e.target.value); setAlpha(next); writeHighlightAlpha(next); }} />
    </label>
    <p className="hl-preview"><span className="hl hl-block">高危</span> <span className="hl hl-mask">遮罩</span> <span className="hl hl-allow">放行</span></p>
    <p className="muted">只存在這個瀏覽器；紅＝實線、黃＝點線、綠＝虛線，調到最淡仍可由線型分辨。</p>
  </section>;
}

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
  return <section className="panel settings-group" aria-label="出境名單">
    <h2>出境名單</h2>
    <p className="muted">名單加密保存在本機、全域生效。黑名單：命中即判高危；遮罩名單：命中片段以占位符出境；白名單：命中片段不送偵測（憑證除外）。</p>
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
const TOGGLES: [keyof Pick<UiPreferences, "thinkingOpen" | "autoScroll" | "codeWrap" | "sidebarOpen" | "inspectorOpen">, string][] = [
  ["thinkingOpen", "本地思考預設展開"], ["autoScroll", "收到回答自動捲到底"], ["codeWrap", "程式碼區塊自動換行"], ["sidebarOpen", "會話欄預設展開"],
  ["inspectorOpen", "對話設定欄預設展開"],
];

// 開啟時才向瀏覽器要通知權限（須在使用者操作內要）；被拒時仍以分頁標題提示（reply-notify 決策 3）。
function NotifyToggle() {
  const [preferences, update] = useUiPreferences();
  const [permission, setPermission] = useState(notificationState);
  return <>
    <label className="switch"><input type="checkbox" checked={preferences.notifyDone} onChange={(e) => {
      const on = e.target.checked;
      update({ notifyDone: on });
      if (on) void askNotificationPermission().then(setPermission);
    }} /><span>背景分頁回覆完成時提示</span></label>
    {preferences.notifyDone && <p className="muted">{permission === "granted" ? "會顯示系統通知（只寫「回覆已完成」，不含問題或回答）並在分頁標題加註。" : "瀏覽器未允許通知，只在分頁標題加註「（已回覆）」。"}</p>}
  </>;
}

function InterfaceSection() {
  const [preferences, update] = useUiPreferences();
  return <section className="panel settings-group" aria-label="介面">
    <h2>介面</h2>
    <p className="muted">只存在這個瀏覽器，立即生效；不含對話內容與金鑰。</p>
    <div className="preference-grid">
      <label>主題<select value={preferences.theme} onChange={(e) => update({ theme: e.target.value as UiPreferences["theme"] })}>{THEMES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>訊息字級<select value={preferences.fontSize} onChange={(e) => update({ fontSize: e.target.value as UiPreferences["fontSize"] })}>{FONT_SIZES.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label>送出鍵<select value={preferences.sendKey} onChange={(e) => update({ sendKey: e.target.value as UiPreferences["sendKey"] })}>{SEND_KEYS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
    </div>
    {TOGGLES.map(([field, label]) => <label className="switch" key={field}><input type="checkbox" checked={preferences[field]} onChange={(e) => update({ [field]: e.target.checked })} /><span>{label}</span></label>)}
    <NotifyToggle />
    <p className="muted">輸入法選字時按 Enter 不會送出。</p>
    <button type="button" className="secondary" onClick={() => savePreferences(DEFAULT_PREFERENCES)}>還原預設</button>
  </section>;
}

const RISK_ACTION_NAMES = { LOCAL: "改由本機模型回答", BLOCK: "拒絕，不回答" } as const;

// 畫面一律以伺服器回應為準：儲存失敗時選取回到伺服器值，不樂觀更新（settings-risk-action D7）。
function RiskActionForm({ settings, onSaved }: { settings: Settings; onSaved: (s: Settings) => void }) {
  const [choice, setChoice] = useState(settings.high_risk_action);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const locked = settings.high_risk_action_source === "ENV";
  async function save() {
    setBusy(true); setMessage(""); setError("");
    try { const saved = parseSettings(await request("/v1/settings", jsonBody("PATCH", { high_risk_action: choice }))); setChoice(saved.high_risk_action); onSaved(saved); setMessage("已儲存"); }
    catch (e) { setChoice(settings.high_risk_action); setError(errorText(e)); }
    finally { setBusy(false); }
  }
  return <>
    <fieldset disabled={locked || busy}>
      <legend>高危內容選雲端模型時</legend>
      <div className="segmented">{(["LOCAL", "BLOCK"] as const).map((value) => <label key={value}><input type="radio" name="high-risk-action" value={value} checked={choice === value} onChange={() => setChoice(value)} /><span>{RISK_ACTION_NAMES[value]}</span></label>)}</div>
    </fieldset>
    <p className="muted">選本機模型（Ollama）時一律本機回答，不受此設定影響。兩種處置都不會把內容送出本機。</p>
    {locked && <p className="muted">由環境變數 HYBRID_HIGH_RISK_ACTION 鎖定；要在這裡修改，請移除該環境變數後重啟。</p>}
    {settings.high_risk_action_source === "FALLBACK" && !error && <p role="alert">設定無法讀取，暫以『拒絕』處理；請重新儲存，若儲存失敗請檢查資料目錄後重啟</p>}
    <button type="button" disabled={locked || busy} onClick={() => void save()}>儲存高危處置</button>
    {message && <p role="status">{message}</p>}
    {error && <p role="alert">{error}</p>}
  </>;
}

// 畫面一律以伺服器回應為準：儲存失敗時滑桿回到伺服器值，不樂觀更新（device-fit-classifier D6）。
function LocalModelSection({ settings }: { settings: Settings | null }) {
  const [server, setServer] = useState<DeviceFit | null>(null);
  const [percent, setPercent] = useState(40);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let active = true;
    void request("/v1/device-fit").then(parseDeviceFit).then((fit) => { if (active) { setServer(fit); setPercent(Math.round(fit.vram_budget_ratio * 100)); setError(""); } }).catch((e: unknown) => { if (active) setError(errorText(e)); });
    return () => { active = false; };
  }, [reload]);
  async function save() {
    if (busy || !server) return;
    setBusy(true); setMessage(""); setError("");
    try {
      const saved = parseDeviceFit(await request("/v1/device-fit", jsonBody("PUT", { vram_budget_ratio: percent / 100 })));
      setServer(saved); setPercent(Math.round(saved.vram_budget_ratio * 100)); setMessage("下次 make dev 起服務時生效");
    } catch (e) { setPercent(Math.round(server.vram_budget_ratio * 100)); setError(errorText(e)); }
    finally { setBusy(false); }
  }
  return <section className="panel settings-group" aria-label="本機模型">
    <h2>本機模型</h2>
    {settings && <dl><dt>分類模型</dt><dd>{settings.classifier_model}</dd></dl>}
    <p className="muted">make dev 起服務前會量測本機已安裝的分類模型，推薦能完全放進顯卡且不超過下列比例的模型；較小的模型較快，但準確度可能較低。</p>
    {!server && !error && <p role="status">正在讀取顯卡預算比例…</p>}
    {server && <fieldset disabled={busy}>
      <label>顯卡預算比例 <output>{percent}%</output>
        <input type="range" min={10} max={90} step={5} value={percent} aria-label="顯卡預算比例"
          onChange={(e) => { setPercent(Number(e.target.value)); setMessage(""); }} />
      </label>
      {server.source === "FALLBACK" && !error && <p className="muted">設定檔無法讀取，暫以 40% 推薦；重新儲存即可恢復。</p>}
      <button type="button" disabled={busy} onClick={() => void save()}>儲存顯卡預算比例</button>
    </fieldset>}
    {message && <p role="status">{message}</p>}
    {error && <><p role="alert">{error}</p>{!server && <button type="button" className="secondary" onClick={() => setReload((n) => n + 1)}>重新讀取顯卡預算比例</button>}</>}
  </section>;
}

const ANSWER_LANGUAGE_NAMES: Record<AnswerLanguageValue, string> = { NONE: "不指定", ZH_HANT: "繁體中文", ZH_HANS: "簡體中文", EN: "英文" };

// answer-language D8：選了即寫入；畫面以伺服器回應為準，失敗時回到伺服器值。固定句只在 gateway，介面只送列舉。
function AnswerLanguageSection() {
  const [server, setServer] = useState<AnswerLanguage | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    void request("/v1/answer-language").then(parseAnswerLanguage).then((value) => { if (active) setServer(value); }).catch((e: unknown) => { if (active) setError(errorText(e)); });
    return () => { active = false; };
  }, []);
  async function choose(language: AnswerLanguageValue) {
    if (busy || !server || language === server.language) return;
    setBusy(true); setMessage(""); setError("");
    try { setServer(parseAnswerLanguage(await request("/v1/answer-language", jsonBody("PUT", { language })))); setMessage("已儲存回答語言"); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }
  return <section className="panel settings-group" aria-label="回答語言">
    <h2>回答語言</h2>
    <p className="muted">選定後，每次提問都會附上一句固定的語言偏好給模型（雲端與本機皆同）；專業術語與名詞可保留原文。</p>
    {!server && !error && <p role="status">正在讀取回答語言…</p>}
    {server && <fieldset disabled={busy}>
      <legend>偏好回答語言</legend>
      <div className="segmented" role="radiogroup" aria-label="偏好回答語言">{ANSWER_LANGUAGES.map((value) => <label key={value}><input type="radio" name="answer-language" value={value} checked={server.language === value} onChange={() => void choose(value)} /><span>{ANSWER_LANGUAGE_NAMES[value]}</span></label>)}</div>
      {server.source === "FALLBACK" && !error && <p className="muted">設定檔無法讀取，暫以「不指定」處理；重新選擇即可恢復。</p>}
    </fieldset>}
    {message && <p role="status">{message}</p>}
    {error && <p role="alert">{error}</p>}
  </section>;
}

// workspace-sidebars 決策 1：左側分類欄＋右側單一分類；非目前分類以 hidden 保留掛載，未儲存輸入不丟。
const SETTINGS_CATEGORIES = [["risk", "風險與出境"], ["model", "模型"], ["cloud", "雲端"], ["interface", "介面"], ["data", "資料"]] as const;
type SettingsCategory = typeof SETTINGS_CATEGORIES[number][0];

export default function SettingsPage() {
  const [category, setCategory] = useState<SettingsCategory>(SETTINGS_CATEGORIES[0][0]);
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
  return <div className="settings-layout">
    <nav className="settings-nav panel" aria-label="設定分類">
      {SETTINGS_CATEGORIES.map(([id, label]) => <button key={id} type="button" aria-pressed={category === id} onClick={() => setCategory(id)}>{label}</button>)}
    </nav>
    <div className="settings-content">
    <div hidden={category !== "risk"}>
    <section className="panel settings-group" aria-label="風險處置">
      <h2>風險處置</h2>
      {settings && <RiskActionForm settings={settings} onSaved={setSettings} />}
      {!settings && !settingsError && <p role="status">正在載入設定…</p>}
      {settingsError && <><p role="alert">{settingsError}</p><button type="button" onClick={() => setReloadSettings((n) => n + 1)}>重新載入設定</button></>}
    </section>
    <RulesSection />
    </div>
    <div hidden={category !== "model"}>
    <LocalModelSection settings={settings} />
    <AnswerLanguageSection />
    <CustomInstructionsSection />
    </div>
    <div hidden={category !== "cloud"}>
    <ProviderControlsSection />
    <section className="panel settings-group" aria-label="供應商金鑰">
      <h2>供應商金鑰</h2>
      <p className="muted">金鑰送出後立即清空；只顯示 gateway 回傳的末四碼。</p>
      <details><summary>本機安全儲存設定</summary><p>API 金鑰以密文保存在本機，主密鑰由作業系統保管；服務重開後沿用原資料。</p><p>首次設定請先停止所有本機 gateway，確認會話 Redis 已啟動，再於專案目錄執行：</p><pre>uv run --project services/gateway python -m hybrid_gateway.storage_ops init</pre><p>已有舊金鑰庫時，先依 docs/secure-storage-operations.md 顯式移轉。金鑰不可用時保留原資料，不要刪除 OS 憑證或改存瀏覽器。</p></details>
      {!keys && !keysError && <p role="status">正在載入金鑰狀態…</p>}
      {keysError && <><p role="alert">{keysError}</p><button type="button" onClick={() => setReloadKeys((n) => n + 1)}>重新載入金鑰狀態</button></>}
      <div className="keys-grid">{keys && PROVIDERS.map((p) => <KeyForm key={`${reloadKeys}-${p}`} status={keys.find((k) => k.provider === p)!} />)}</div>
    </section>
    </div>
    <div hidden={category !== "interface"}>
    <InterfaceSection />
    <DisplaySection />
    </div>
    <div hidden={category !== "data"}>
    <DataControls />
    </div>
    </div>
  </div>;
}
