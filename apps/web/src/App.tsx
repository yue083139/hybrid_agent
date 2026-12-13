import { useEffect, useRef, useState } from "react";
import { scrollPageToBottom } from "./autoScroll";
import { errorText, jsonBody, parseChat, parseModels, parseSettings, PROVIDERS, PROVIDER_NAMES, request, streamRequest, StreamStopped, type ChatResponse, type CloudProvider, type Mark, type Override, type ProviderModel } from "./api";
import { MARK_HINT, MarkEditor } from "./BlockReview";
import ChatResult from "./ChatResult";
import ConversationInspector from "./ConversationInspector";
import { useClassifierModel } from "./localModel";
import Conversations from "./Conversations";
import SettingsPage from "./SettingsPage";
import { savedModel, saveModel } from "./modelPreferences";
import { submitOnKey, useResolvedTheme, useUiPreferences } from "./uiPreferences";
import { DISABLED_HINT, UNAVAILABLE_HINT, useProviderControls } from "./providerControls";
import Elapsed from "./Elapsed";
import ShortcutHelp from "./ShortcutHelp";
import { notifyReplyDone } from "./notify";
import { focusComposer, HELP_EVENT, KEYS, useShortcuts } from "./shortcuts";
import "./App.css";

type Page = "chat" | "settings" | "conversations";

// 進站預設第一頁；頁面識別字 chat 不隨顯示名稱改（workspace-sidebars 決策 8）。
// 頁標題與說明一起放左上角（unified-soft-ui 決策 5）。
const PAGES: { id: Page; label: string; hint?: string }[] = [
  { id: "conversations", label: "會話", hint: "會話加密保存在本機。重開可續聊；最近完整輪次會在每次送出前重新判定。" },
  { id: "chat", label: "臨時對話", hint: "對話只留在這個分頁，重新整理即清空；每則獨立判定與回答，不帶前文，要多輪續聊請用「會話」。" },
  { id: "settings", label: "設定" },
];

export default function App() {
  const [page, setPage] = useState<Page>(PAGES[0].id);
  const [message, setMessage] = useState("");
  // 放回輸入框一律清掉草稿標記：標記碼位是照舊草稿算的，錯位套上會把原文誤放行（同 chat-ergonomics 評審 B-1）。
  const putBack = (text: string) => { setMessage(text); setMarking(false); setDraftMarks([]); setTimeout(focusComposer, 0); };
  // 未手改時跟隨分類模型；切回 Ollama 即回到跟隨（workspace-sidebars 決策 3）。
  const classifier = useClassifierModel();
  const [manualModel, setModel] = useState<string | null>(null);
  const model = manualModel ?? classifier.model;
  const [provider, setProvider] = useState<"ollama" | CloudProvider>("ollama");
  const [cloudModel, setCloudModel] = useState("");
  const [models, setModels] = useState<ProviderModel[] | null>(null);
  const [showOtherModels, setShowOtherModels] = useState(false);
  const otherToggleRef = useRef<HTMLButtonElement>(null);
  const cloudModelRef = useRef("");
  const [modelError, setModelError] = useState("");
  const [modelReload, setModelReload] = useState(0);
  type Target = { provider: "ollama" | CloudProvider; model: string; reasoning_effort?: string };
  // draft＝串流中已收到的逐段文字；stopped＝使用者按停止，草稿轉為本機項目（/v1/chat 本就不保存，streaming-replies D7）。
  const [entries, setEntries] = useState<{ message: string; marks: Mark[]; target: Target; result?: ChatResponse; error?: string; draft?: string; stopped?: boolean }[]>([]);
  const abortRef = useRef<AbortController | null>(null);
  const [marking, setMarking] = useState(false);
  const [draftMarks, setDraftMarks] = useState<Mark[]>([]);
  const [busy, setBusy] = useState(false);
  const [preferences] = useUiPreferences();
  const [showHelp, setShowHelp] = useState(false);
  useShortcuts([
    { ...KEYS.help, run: () => setShowHelp((shown) => !shown) },
    { ...KEYS.focus, run: () => focusComposer() },
  ]);
  useEffect(() => {
    const open = () => setShowHelp(true);
    window.addEventListener(HELP_EVENT, open);
    return () => window.removeEventListener(HELP_EVENT, open);
  }, []);
  const theme = useResolvedTheme(preferences.theme);
  useEffect(() => {
    const root = document.documentElement;
    root.dataset.theme = theme;
    root.dataset.fontSize = preferences.fontSize;
    root.dataset.codeWrap = String(preferences.codeWrap);
  }, [theme, preferences.fontSize, preferences.codeWrap]);
  const settled = entries.filter((entry) => entry.result || entry.error || entry.stopped).length;
  useEffect(() => {
    if (preferences.autoScroll && settled > 0) scrollPageToBottom();
  }, [settled, preferences.autoScroll]);
  const controls = useProviderControls(page === "chat");
  const providerEnabled = controls.enabled;
  const cloudBlocked = provider !== "ollama" && !controls.enabled(provider);
  const targetModel = provider === "ollama" ? model : cloudModel;
  const localPending = provider === "ollama" && !classifier.ready;
  const cloudSelectionReady = provider === "ollama" || Boolean(models?.some((item) => item.id === targetModel));
  useEffect(() => {
    // 停用（或控制尚未載入）的供應商不請求模型清單（provider-controls D7）。
    if (page !== "chat" || provider === "ollama" || !providerEnabled(provider)) return;
    let active = true;
    void request(`/v1/providers/${provider}/models`).then((value) => parseModels(value, provider)).then((result) => {
      if (active) {
        setModels(result.models);
        setShowOtherModels(false);
        const retained = result.models.some((item) => item.id === cloudModelRef.current)
          ? cloudModelRef.current
          : "";
        const nextModel = retained || result.models.find((item) => item.tier === "primary")?.id || "";
        cloudModelRef.current = nextModel;
        setCloudModel(nextModel);
      }
    }).catch((e: unknown) => { if (active) setModelError(errorText(e)); });
    return () => { active = false; };
  }, [provider, page, modelReload, providerEnabled]);
  function reloadModels() {
    setModels(null); setModelError(""); setShowOtherModels(false); setModelReload((n) => n + 1);
  }
  function changeProvider(next: "ollama" | CloudProvider) {
    setProvider(next);
    if (next === "ollama") setModel(null);
    setModels(null);
    setModelError("");
    cloudModelRef.current = next === "ollama" ? "" : savedModel(next);
    setCloudModel("");
    setShowOtherModels(false);
  }
  function selectCloudModel(id: string) {
    cloudModelRef.current = id;
    setCloudModel(id);
    if (provider !== "ollama") saveModel(provider, id);
  }
  const messageLength = Array.from(message).length;
  // 送出鈕不可用時以可見文字說明原因（chat-ergonomics 決策 5）。上限 11,000 碼位由 gateway 判定，此處只提示。
  const blockedReason = busy ? "正在等待上一則回覆" : cloudBlocked ? DISABLED_HINT : localPending ? "正在載入本地模型設定" : !targetModel || !cloudSelectionReady ? "請先選擇模型" : !message.trim() ? "請先輸入訊息" : "";
  async function send() {
    if (blockedReason) return;
    const selected = models?.find((item) => item.id === targetModel);
    const target: Target = provider === "ollama"
      ? { provider, model: targetModel }
      : { provider, model: targetModel, ...(selected?.default_reasoning_effort ? { reasoning_effort: selected.default_reasoning_effort } : {}) };
    const text = message;
    const marks = marking ? draftMarks : [];
    setMessage(""); setMarking(false); setDraftMarks([]);
    await dispatch(text, marks, target);
  }
  // 依標記重送與人工覆寫都另起一則，原判定保留在畫面上。
  async function dispatch(text: string, marks: Mark[], target: Target, override?: Override) {
    if (busy) return;
    const index = entries.length;
    setBusy(true);
    setEntries((previous) => [...previous, { message: text, marks, target }]);
    const controller = new AbortController();
    abortRef.current = controller;
    const update = (change: (entry: typeof entries[number]) => typeof entries[number]) =>
      setEntries((previous) => previous.map((entry, i) => i === index ? change(entry) : entry));
    try {
      const body = { message: text, target, ...(marks.length ? { marks } : {}), ...(override ? { override } : {}) };
      const done = await streamRequest("/v1/chat/stream", { ...jsonBody("POST", body), signal: controller.signal }, (delta) => update((entry) => ({ ...entry, draft: (entry.draft ?? "") + delta })));
      const result = parseChat(done);
      update((entry) => ({ ...entry, result, draft: undefined }));
      notifyReplyDone(true);
    } catch (e) {
      // 停止不是失敗：保留已顯示的草稿、不發通知（D7）。
      if (e instanceof StreamStopped) update((entry) => ({ ...entry, stopped: true }));
      else {
        update((entry) => ({ ...entry, draft: undefined, error: errorText(e) }));
        notifyReplyDone(false);
      }
    } finally { abortRef.current = null; setBusy(false); }
  }
  // 本機處理＝改以分類用的本地模型重送同一則，不帶覆寫；gateway 對本地目標一律本地回答（override-three-choices D4）。
  async function processLocally(text: string, marks: Mark[]) {
    try {
      const settings = parseSettings(await request("/v1/settings"));
      await dispatch(text, marks, { provider: "ollama", model: settings.classifier_model });
    } catch (e) {
      setEntries((previous) => [...previous, { message: text, marks, target: { provider: "ollama", model: "" }, error: errorText(e) }]);
    }
  }
  return (
    <div className="app-shell">
      <div className="backdrop" aria-hidden="true" />
      {/* 品牌併入 sticky 玻璃選單列，不另設頁首列（unified-soft-ui 決策 4）。 */}
      <nav className="main-nav" aria-label="主選單">
        <span className="brand"><span className="brand-mark" aria-hidden="true">H</span><span className="brand-name">hybrid_agent</span><span className="brand-pill">本機優先</span></span>
        {PAGES.map((p) => (
          <button key={p.id} type="button" aria-pressed={page === p.id} onClick={() => { if (p.id !== page && p.id === "chat") { setModels(null); setModelError(""); setCloudModel(""); } setPage(p.id); }}>
            {p.label}
          </button>
        ))}
      </nav>
      <main>
        <div className="page-head"><h1>{PAGES.find((p) => p.id === page)!.label}</h1>{PAGES.find((p) => p.id === page)!.hint && <p className="muted">{PAGES.find((p) => p.id === page)!.hint}</p>}</div>
        {page === "settings" ? <SettingsPage /> : page === "conversations" ? <Conversations /> : <div className="workspace">
          <div className="workspace-body">
          <div className="conversation" aria-label="對話紀錄" aria-live="polite">
            {entries.length === 0 && <div className="empty-state"><h2>從一則訊息開始</h2><p>送出後會顯示 gateway 的風險判定與實際路由。</p></div>}
            {entries.map((entry, i) => <article className="panel" key={i} aria-label={`第 ${i + 1} 則訊息`}>
              <h2>你</h2>
              {entry.result ? <ChatResult message={entry.message} result={entry.result} review={{ judgedMarks: entry.marks, disabled: busy, cloudBlocked: entry.target.provider !== "ollama" && !controls.enabled(entry.target.provider) ? DISABLED_HINT : undefined, onResend: (marks, override) => dispatch(entry.message, marks, entry.target, override), onLocal: () => processLocally(entry.message, entry.marks) }} edit={{ replacesDraft: message.trim() !== "" && message !== entry.message, onEdit: () => putBack(entry.message) }} /> : <><p className="message">{entry.message}</p>{entry.stopped ? <><div className="answer"><p className="answer-text">{entry.draft ?? ""}</p></div><p className="muted stopped-note">已停止生成</p></> : entry.error ? <><p role="alert">{entry.error}</p><div className="actions-inline"><button type="button" className="secondary" disabled={busy || (entry.target.provider !== "ollama" && !controls.enabled(entry.target.provider))} onClick={() => void dispatch(entry.message, entry.marks, entry.target)}>重試</button><button type="button" className="secondary" onClick={() => putBack(entry.message)}>放回輸入框</button></div></> : entry.draft ? <><div className="answer draft"><p className="answer-text">{entry.draft}</p></div><p role="status" className="muted">生成中…</p></> : <p role="status">正在等待 gateway…<Elapsed /></p>}</>}
            </article>)}
          </div>
          </div>
          {/* 模型區移入右側欄；輸入元件以 form 屬性綁回表單，保留原生必填與格式檢查（workspace-sidebars 決策 2）。 */}
          <ConversationInspector id="chat-inspector">
            <div className="model-controls"><label>供應商<select form="chat-composer" disabled={busy} value={provider} onChange={(e) => changeProvider(e.target.value as "ollama" | CloudProvider)}><option value="ollama">Ollama（本地）</option>{PROVIDERS.map((p) => <option key={p} value={p} disabled={controls.shownDisabled(p)}>{PROVIDER_NAMES[p]}（雲端）{controls.shownDisabled(p) ? "（已停用）" : ""}</option>)}</select></label>
              {provider === "ollama" ? <label>模型 ID<input form="chat-composer" value={model} onChange={(e) => setModel(e.target.value)} pattern="[A-Za-z0-9._:\-]{1,128}" required disabled={busy} /></label> :
                <label>{PROVIDER_NAMES[provider]} 模型<select form="chat-composer" value={cloudModel} onChange={(e) => selectCloudModel(e.target.value)} disabled={busy || !models?.length} required><option value="">請選擇模型</option><optgroup label="主力模型">{models?.filter((item) => item.tier === "primary").map((item) => <option key={item.id} value={item.id}>{item.id}</option>)}</optgroup>{models?.some((item) => item.tier === "other" && item.id === cloudModel) && <optgroup label="目前選取的其他模型">{models.filter((item) => item.id === cloudModel).map((item) => <option key={item.id} value={item.id}>{item.id}</option>)}</optgroup>}</select></label>}</div>
            {controls.failed && <p role="alert">{UNAVAILABLE_HINT}</p>}
            {provider !== "ollama" && controls.shownDisabled(provider) && !controls.failed && <p role="alert">{DISABLED_HINT}</p>}
            {provider !== "ollama" && !cloudBlocked && <div>
              {!models && !modelError && <p role="status">正在載入{PROVIDER_NAMES[provider]}模型…</p>}
              {modelError && <><p role="alert">{modelError}</p><button className="secondary" type="button" disabled={busy} onClick={() => setPage("settings")}>前往設定</button></>}
              {models?.length === 0 && <p>目前沒有可選模型，請確認{PROVIDER_NAMES[provider]}帳號權限。</p>}
              {models && !models.some((item) => item.tier === "primary") && <p role="alert">沒有合格主力模型</p>}
              {!!models?.some((item) => item.tier === "other") && <>
                <button ref={otherToggleRef} className="secondary" type="button" aria-expanded={showOtherModels} aria-controls="other-model-options" onClick={() => {
                  if (showOtherModels && document.getElementById("other-model-options")?.contains(document.activeElement)) otherToggleRef.current?.focus();
                  setShowOtherModels((shown) => !shown);
                }}>其他模型（封存）</button>
                <div id="other-model-options" className="other-models" data-expanded={showOtherModels} aria-hidden={!showOtherModels}>
                  <div><label>其他模型選擇<select form="chat-composer" tabIndex={showOtherModels ? 0 : -1} value={models.some((item) => item.tier === "other" && item.id === cloudModel) ? cloudModel : ""} onChange={(e) => selectCloudModel(e.target.value)} disabled={busy || !showOtherModels}><option value="">請選擇其他模型</option>{models.filter((item) => item.tier === "other").map((item) => <option key={item.id} value={item.id}>{item.id}</option>)}</select></label></div>
                </div>
              </>}
              <p className="muted">清單可能含非文字模型；若無法回答，請改選其他模型。</p>
              <button className="secondary" type="button" disabled={busy} onClick={reloadModels}>重新載入模型</button>
            </div>}
          </ConversationInspector>
          <form id="chat-composer" className="composer panel" onSubmit={(e) => { e.preventDefault(); void send(); }}>
            <label htmlFor="message">訊息</label>
            <textarea id="message" value={message} onChange={(e) => { setMessage(e.target.value); setDraftMarks([]); }} onKeyDown={(e) => submitOnKey(e, preferences.sendKey)} rows={1} required placeholder="輸入想詢問的內容…" />
            {marking && message && <div className="mark-preview"><p className="muted">{MARK_HINT}</p><MarkEditor text={message} highlights={[]} spans={[]} marks={draftMarks} onChange={setDraftMarks} /></div>}
            <div className="actions"><span className="muted">{provider !== "ollama" ? "每則訊息先在本機判定風險" : "使用本地模型回答"}</span><button type="button" className="secondary" aria-pressed={marking} disabled={busy || !message} onClick={() => { setMarking((value) => !value); setDraftMarks([]); }}>標記後送出</button><button type="submit" disabled={Boolean(blockedReason)} aria-describedby={blockedReason ? "chat-send-reason" : undefined}>{busy ? "處理中…" : "送出訊息"}</button>{busy && <button type="button" className="secondary" aria-label="停止生成" onClick={() => abortRef.current?.abort()}>停止</button>}</div>
            <p className="muted char-count" data-over={messageLength > 11000}>{messageLength.toLocaleString("en-US")}／11,000</p>
            {blockedReason && <p id="chat-send-reason" className="muted send-reason">{blockedReason}</p>}
            <p className="muted target-summary">目前目標：{provider === "ollama" ? `Ollama（本地）・${model}` : `${PROVIDER_NAMES[provider]}・${cloudModel || "尚未選擇模型"}`}</p>
          </form>
        </div>}
      </main>
      {showHelp && <ShortcutHelp sendKey={preferences.sendKey} onClose={() => setShowHelp(false)} />}
    </div>
  );
}
