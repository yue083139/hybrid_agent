// 欄位與列舉依 contracts/openapi.yaml；網路回應先驗證，再進入介面記憶體。
export const PROVIDERS = ["openai", "gemini", "anthropic"] as const;
export type CloudProvider = typeof PROVIDERS[number];
export const PROVIDER_NAMES: Record<CloudProvider, string> = { openai: "OpenAI", gemini: "Gemini", anthropic: "Claude（Anthropic）" };
export const LEVELS = { SAFE: "安全", SENSITIVE: "敏感", HIGH_RISK: "高危" } as const;
export const CATEGORIES = { PII: "個資", CONTRACT: "合約", COMPANY_CONFIDENTIAL: "公司機密", CREDENTIAL: "憑證", NONE: "無" } as const;
export const REASONS = {
  CREDENTIAL: "偵測到憑證", PROMPT_INJECTION: "偵測到提示詞注入",
  CLASSIFIER_UNAVAILABLE: "分類模型無法使用", CLASSIFIER_INVALID_OUTPUT: "分類結果無法解析",
  CLASSIFIER_TRUNCATED: "分類結果不完整", MODEL_INCONSISTENT: "分類結果不一致",
  MODEL_FLAGGED: "模型標記為高危", SEMANTIC_RULE: "本地語意規則判定高危", MASKED: "敏感片段已遮罩", CLEAN: "判定完成",
  UNMATCHED: "敏感內容無法完整遮罩", INPUT_TOO_LONG: "訊息過長", LOCAL_UNAVAILABLE: "本地模型無法使用",
  USER_BLOCK: "命中你的黑名單或標為高危的片段", RULES_UNAVAILABLE: "出境名單無法讀取", USER_OVERRIDE: "已由你確認送出",
} as const;
const SPAN_TYPES = ["TW_NATIONAL_ID", "MOBILE_PHONE", "EMAIL", "CREDIT_CARD", "TAX_ID", "API_KEY", "PASSWORD", "USER_MASK", "USER_BLOCK", "BLOCK_MASKED"];
const HIGHLIGHT_KINDS = ["BLOCK", "MASK", "ALLOW"] as const;
const HIGHLIGHT_SOURCES = ["RULE", "SEMANTIC", "INJECTION", "DENY_LIST", "MASK_LIST", "ALLOW_LIST", "USER_MARK", "MODEL_CHUNK", "RULES", "HISTORY", "CREDENTIAL", "UNJUDGED"] as const;
export const MARK_ACTIONS = ["MASK", "BLOCK", "ALLOW"] as const;
export type MarkAction = typeof MARK_ACTIONS[number];
export interface Span { start: number; end: number; type: string }
export interface Highlight { start: number; end: number; kind: typeof HIGHLIGHT_KINDS[number]; source: typeof HIGHLIGHT_SOURCES[number] }
export interface Mark { start: number; end: number; action: MarkAction }
export type OverrideMode = "RAW" | "MASK_ALL";
export interface Override { mode: OverrideMode; content_sha256: string; acknowledged_reason: keyof typeof REASONS; acknowledged_categories: (keyof typeof CATEGORIES)[]; credential_phrase?: string }
export const RULE_LISTS = ["allow", "mask", "deny"] as const;
export interface Rule { id: string; list: typeof RULE_LISTS[number]; text: string; created_at: string }
export interface Source { url: string; title: string }
export interface ChatResponse {
  answer: string | null;
  level: keyof typeof LEVELS;
  categories: (keyof typeof CATEGORIES)[];
  spans: Span[];
  highlights: Highlight[];
  reason_code: keyof typeof REASONS;
  route: "CLOUD" | "CLOUD_MASKED" | "LOCAL" | "BLOCK";
  requested_provider: CloudProvider | "ollama";
  sources: Source[];
  thinking: string | null;
  instructions_status: InstructionsStatus;
  // 只在串流被停止時出現（streaming-replies D6）；未停止時不帶此鍵。
  stopped?: true;
}
// custom-instructions：欄位照 contracts/openapi.yaml CustomInstructions／InstructionsVerdict／InstructionsStatus。
export const INSTRUCTIONS_LIMIT = 1500;
const INSTRUCTIONS_STATUSES = ["NONE", "APPLIED", "APPLIED_MASKED", "WITHHELD"] as const;
export type InstructionsStatus = typeof INSTRUCTIONS_STATUSES[number];
export interface InstructionsVerdict { level: keyof typeof LEVELS; reason_code: keyof typeof REASONS; categories: (keyof typeof CATEGORIES)[] }
export interface CustomInstructions { text: string; enabled: boolean; updated_at: string; verdict: InstructionsVerdict | null }
export const RISK_ACTION_SOURCES = ["DEFAULT", "RUNTIME", "ENV", "FALLBACK"] as const;
export interface Settings { high_risk_action: "LOCAL" | "BLOCK"; high_risk_action_source: typeof RISK_ACTION_SOURCES[number]; classifier_model: string }
// history-data-controls：欄位照 contracts/openapi.yaml RetentionSettings／PurgeResult／HistoryExport。
export const RETENTION_OPTIONS = [null, 30, 90, 365] as const;
export type RetentionDays = typeof RETENTION_OPTIONS[number];
export interface Retention { retention_days: RetentionDays; revision: number; last_sweep: { status: "never" | "ok" | "failed"; at: string | null; deleted: number; compacted: boolean } }
export interface PurgeResult { deleted: number; compacted: boolean; backups: "ok" | "failed" | "none" }
export interface HistoryExport { format: "hybrid_agent.history-export"; version: 1; mode: "masked" | "original"; exported_at: string; conversations: unknown[] }
export interface KeyStatus { provider: CloudProvider; configured: boolean; last4: string | null; updated_at: string | null }
export type ReasoningEffort = "low" | "medium" | "high";
export interface ProviderModel {
  id: string;
  tier: "primary" | "other";
  supported_reasoning_efforts: ReasoningEffort[];
  default_reasoning_effort: ReasoningEffort | null;
}
export interface ProviderModels { provider: CloudProvider; models: ProviderModel[] }
// device-fit-classifier：欄位照 contracts/openapi.yaml DeviceFit；只影響下次 make dev 的模型推薦。
export const DEVICE_FIT_SOURCES = ["DEFAULT", "RUNTIME", "FALLBACK"] as const;
export interface DeviceFit { vram_budget_ratio: number; source: typeof DEVICE_FIT_SOURCES[number] }
// provider-controls：欄位照 contracts/openapi.yaml ProviderControls。
export interface ProviderControls { web_search: boolean; providers: Record<CloudProvider, boolean> }

export class ApiError extends Error {}
// 自訂指示未設定是正常狀態，不當錯誤顯示。
export class InstructionsNotSet extends ApiError {}
const invalid = () => new ApiError("回應格式不符契約，請稍後重試");
function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) throw invalid();
  return value as Record<string, unknown>;
}
function member<T extends string>(value: unknown, choices: readonly T[]): T {
  if (typeof value !== "string" || !choices.includes(value as T)) throw invalid();
  return value as T;
}

// 與 contracts/openapi.yaml Source.url 同式；來源是第三方網址，需擋 javascript: 與空主機名。
const SOURCE_URL = /^https:\/\/[^\s/?#:@]+(:[0-9]+)?([/?#][^\s]*)?$/;
function parseSources(value: unknown, route: ChatResponse["route"]): Source[] {
  if (!Array.isArray(value) || value.length > 20) throw invalid();
  if ((route === "LOCAL" || route === "BLOCK") && value.length > 0) throw invalid();
  return value.map((item) => {
    const source = object(item);
    if (Object.keys(source).some((k) => k !== "url" && k !== "title")) throw invalid();
    const { url, title } = source;
    if (typeof url !== "string" || url.length > 2048 || !SOURCE_URL.test(url)) throw invalid();
    if (typeof title !== "string" || title.length === 0 || Array.from(title).length > 300) throw invalid();
    return { url, title };
  });
}

export function parseChat(value: unknown): ChatResponse {
  const v = object(value);
  const level = member(v.level, Object.keys(LEVELS) as (keyof typeof LEVELS)[]);
  const route = member(v.route, ["CLOUD", "CLOUD_MASKED", "LOCAL", "BLOCK"] as const);
  const provider = member(v.requested_provider, [...PROVIDERS, "ollama"] as const);
  if (!(v.answer === null || typeof v.answer === "string") || !Array.isArray(v.categories) || !Array.isArray(v.spans)) throw invalid();
  if ((level === "HIGH_RISK" || provider === "ollama") && route !== "LOCAL" && route !== "BLOCK") throw invalid();
  if (level === "SENSITIVE" && route === "CLOUD") throw invalid();
  if (route === "BLOCK" && v.answer !== null) throw invalid();
  if ((route === "CLOUD" || route === "CLOUD_MASKED") && typeof v.answer !== "string") throw invalid();
  const thinking = v.thinking ?? null;
  if (!(thinking === null || typeof thinking === "string") || (thinking !== null && route !== "LOCAL")) throw invalid();
  const range = (item: Record<string, unknown>) => {
    if (!Number.isInteger(item.start) || !Number.isInteger(item.end) || (item.start as number) < 0 || (item.end as number) <= (item.start as number)) throw invalid();
    return { start: item.start as number, end: item.end as number };
  };
  const spans = v.spans.map((value) => {
    const span = object(value);
    return { ...range(span), type: member(span.type, SPAN_TYPES) };
  });
  // 舊版 gateway 不帶 highlights，視為無標示。
  if (v.highlights !== undefined && !Array.isArray(v.highlights)) throw invalid();
  const highlights = ((v.highlights ?? []) as unknown[]).map((value) => {
    const item = object(value);
    if (Object.keys(item).some((k) => !["start", "end", "kind", "source"].includes(k))) throw invalid();
    return { ...range(item), kind: member(item.kind, HIGHLIGHT_KINDS), source: member(item.source, HIGHLIGHT_SOURCES) };
  });
  // 舊版 gateway 不帶 instructions_status，視為 NONE；拒絕路由必為 NONE（契約不變式）。
  const instructionsStatus = member(v.instructions_status ?? "NONE", INSTRUCTIONS_STATUSES);
  if (route === "BLOCK" && instructionsStatus !== "NONE") throw invalid();
  // 契約不變量：停止 ⇒ 雲端或本地路由、answer 為字串、無來源。
  if (v.stopped !== undefined && (v.stopped !== true || route === "BLOCK" || typeof v.answer !== "string" || (Array.isArray(v.sources) && v.sources.length > 0))) throw invalid();
  return {
    ...(v.stopped === true ? { stopped: true as const } : {}),
    answer: v.answer, level, route, requested_provider: provider, spans, highlights, sources: parseSources(v.sources, route), thinking, instructions_status: instructionsStatus,
    categories: v.categories.map((c) => member(c, Object.keys(CATEGORIES) as (keyof typeof CATEGORIES)[])),
    reason_code: member(v.reason_code, Object.keys(REASONS) as (keyof typeof REASONS)[]),
  };
}

export function parseInstructions(value: unknown): CustomInstructions {
  const v = object(value);
  if (Object.keys(v).some((k) => !["text", "enabled", "updated_at", "verdict"].includes(k))) throw invalid();
  if (typeof v.text !== "string" || !v.text.trim() || Array.from(v.text).length > INSTRUCTIONS_LIMIT || typeof v.enabled !== "boolean" || typeof v.updated_at !== "string") throw invalid();
  let verdict: InstructionsVerdict | null = null;
  if (v.verdict !== null) {
    const item = object(v.verdict);
    if (!Array.isArray(item.categories)) throw invalid();
    verdict = {
      level: member(item.level, Object.keys(LEVELS) as (keyof typeof LEVELS)[]),
      reason_code: member(item.reason_code, Object.keys(REASONS) as (keyof typeof REASONS)[]),
      categories: item.categories.map((c) => member(c, Object.keys(CATEGORIES) as (keyof typeof CATEGORIES)[])),
    };
  }
  return { text: v.text, enabled: v.enabled, updated_at: v.updated_at, verdict };
}

export function parseRule(value: unknown): Rule {
  const v = object(value);
  if (Object.keys(v).some((k) => !["id", "list", "text", "created_at"].includes(k))) throw invalid();
  if (typeof v.id !== "string" || !/^[0-9a-f]{32}$/.test(v.id) || typeof v.text !== "string" || !v.text || typeof v.created_at !== "string") throw invalid();
  return { id: v.id, list: member(v.list, RULE_LISTS), text: v.text, created_at: v.created_at };
}
export function parseRules(value: unknown): Rule[] {
  const v = object(value);
  if (!Array.isArray(v.rules)) throw invalid();
  return v.rules.map(parseRule);
}

export function parseSettings(value: unknown): Settings {
  const v = object(value);
  if (typeof v.classifier_model !== "string") throw invalid();
  return { high_risk_action: member(v.high_risk_action, ["LOCAL", "BLOCK"] as const), high_risk_action_source: member(v.high_risk_action_source, RISK_ACTION_SOURCES), classifier_model: v.classifier_model };
}
const count = (value: unknown) => {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) throw invalid();
  return value;
};
export function parseRetention(value: unknown): Retention {
  const v = object(value);
  const sweep = object(v.last_sweep);
  if (!RETENTION_OPTIONS.includes(v.retention_days as RetentionDays)) throw invalid();
  if (typeof sweep.compacted !== "boolean" || (sweep.at !== null && typeof sweep.at !== "string")) throw invalid();
  return {
    retention_days: v.retention_days as RetentionDays,
    revision: count(v.revision),
    last_sweep: { status: member(sweep.status, ["never", "ok", "failed"] as const), at: sweep.at as string | null, deleted: count(sweep.deleted), compacted: sweep.compacted },
  };
}
export function parsePurge(value: unknown): PurgeResult {
  const v = object(value);
  if (typeof v.compacted !== "boolean") throw invalid();
  return { deleted: count(v.deleted), compacted: v.compacted, backups: member(v.backups, ["ok", "failed", "none"] as const) };
}
export function parseExport(value: unknown): HistoryExport {
  const v = object(value);
  if (v.format !== "hybrid_agent.history-export" || v.version !== 1 || typeof v.exported_at !== "string" || !Array.isArray(v.conversations)) throw invalid();
  return { format: v.format, version: 1, mode: member(v.mode, ["masked", "original"] as const), exported_at: v.exported_at, conversations: v.conversations };
}
export function parseKey(value: unknown): KeyStatus {
  const v = object(value);
  if (typeof v.configured !== "boolean" || !(v.last4 === null || (typeof v.last4 === "string" && Array.from(v.last4).length <= 4))) throw invalid();
  if (!(v.updated_at === null || (typeof v.updated_at === "string" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(v.updated_at) && Number.isFinite(Date.parse(v.updated_at))))) throw invalid();
  return { provider: member(v.provider, PROVIDERS), configured: v.configured, last4: v.last4, updated_at: v.updated_at };
}
export function parseKeys(value: unknown): KeyStatus[] {
  const v = object(value);
  if (!Array.isArray(v.keys)) throw invalid();
  const keys = v.keys.map(parseKey);
  if (keys.length !== 3 || new Set(keys.map((k) => k.provider)).size !== 3) throw invalid();
  return keys;
}

export function parseModels(value: unknown, expected?: CloudProvider): ProviderModels {
  const v = object(value);
  const provider = member(v.provider, PROVIDERS);
  if ((expected && provider !== expected) || !Array.isArray(v.models)) throw invalid();
  const models = v.models.map((value) => {
    const item = object(value);
    const fields = ["id", "tier", "supported_reasoning_efforts", "default_reasoning_effort"];
    if (Object.keys(item).some((key) => !fields.includes(key))) throw invalid();
    if (typeof item.id !== "string" || !/^[A-Za-z0-9._:-]{1,128}$/.test(item.id)) throw invalid();
    const tier = member(item.tier, ["primary", "other"] as const);
    if (!Array.isArray(item.supported_reasoning_efforts)) throw invalid();
    const supported_reasoning_efforts = item.supported_reasoning_efforts.map((effort) => member(effort, ["low", "medium", "high"] as const));
    if (new Set(supported_reasoning_efforts).size !== supported_reasoning_efforts.length) throw invalid();
    const default_reasoning_effort = item.default_reasoning_effort === null ? null : member(item.default_reasoning_effort, ["low", "medium", "high"] as const);
    if (default_reasoning_effort !== null && !supported_reasoning_efforts.includes(default_reasoning_effort)) throw invalid();
    return { id: item.id, tier, supported_reasoning_efforts, default_reasoning_effort };
  });
  return { provider, models };
}

export function parseProviderControls(value: unknown): ProviderControls {
  const v = object(value);
  const providers = object(v.providers);
  if (Object.keys(v).sort().join() !== "providers,web_search" || typeof v.web_search !== "boolean") throw invalid();
  if (Object.keys(providers).sort().join() !== [...PROVIDERS].sort().join() || PROVIDERS.some((p) => typeof providers[p] !== "boolean")) throw invalid();
  return { web_search: v.web_search, providers: { openai: providers.openai as boolean, gemini: providers.gemini as boolean, anthropic: providers.anthropic as boolean } };
}

// 以整數步數比對 0.05 格點，避開浮點 multipleOf 的誤差；回傳值為格點上的精確值。
export function parseDeviceFit(value: unknown): DeviceFit {
  const v = object(value);
  if (Object.keys(v).sort().join() !== "source,vram_budget_ratio") throw invalid();
  const ratio = v.vram_budget_ratio;
  if (typeof ratio !== "number" || !Number.isFinite(ratio)) throw invalid();
  const steps = Math.round(ratio * 20);
  if (Math.abs(ratio * 20 - steps) > 1e-9 || steps < 2 || steps > 18) throw invalid();
  return { vram_budget_ratio: steps / 20, source: member(v.source, DEVICE_FIT_SOURCES) };
}

export function parseConnection(value: unknown, expected?: CloudProvider): void {
  const v = object(value);
  const provider = member(v.provider, PROVIDERS);
  if ((expected && provider !== expected) || v.connected !== true) throw invalid();
}

// 錯誤碼文案；會話輪次的 error_code 與串流 error 事件共用（streaming-replies D7）。
export const LOCAL_UNAVAILABLE_TEXT = "本機模型中途沒有回應，回答未保存";
const CODE_MESSAGES: Record<string, string> = { OVERRIDE_STALE: "判定已變更，請重新檢視後再確認送出", OVERRIDE_CONFIRMATION_REQUIRED: "請逐字輸入確認詞後再送出", RULES_UNAVAILABLE: "出境名單目前無法讀取，請檢查本機金鑰庫", RULE_DUPLICATE: "名單已有相同規則", RULE_LIMIT: "名單已達 500 條上限", RULE_NOT_FOUND: "規則已不存在，請重新載入", SETTING_LOCKED: "高危處置由環境變數 HYBRID_HIGH_RISK_ACTION 鎖定，無法在此修改", SETTINGS_UNAVAILABLE: "資料目錄無法存取，請檢查後重啟", CONVERSATION_NOT_FOUND: "會話已刪除或不存在，請重新載入", REVISION_CONFLICT: "會話已被更新，已重新讀取；請確認後再送出", CONVERSATION_BUSY: "此會話仍在處理其他請求，請稍後確認", REQUEST_CONFLICT: "相同請求識別碼的內容不同，請重新載入", REQUEST_OUTCOME_UNKNOWN: "生成結果未知；不會自動重送，請明確以新請求重試", CONTEXT_LIMIT: "完整訊息超過上下文限額，請縮短後重試", HISTORY_LIMIT: "會話儲存已達上限：此會話已滿時請開新會話繼續；會話總數或儲存容量已滿時請刪除不需要的會話", HISTORY_UNAVAILABLE: "未確認保存，會話儲存目前無法使用；請恢復後重新確認", HISTORY_KEY_UNAVAILABLE: "會話金鑰不可用，未確認保存；請檢查本機金鑰設定", HISTORY_CORRUPT: "會話資料無法驗證，已停止讀寫；請檢查備份", HISTORY_CONFIRMATION_REQUIRED: "需要先確認才能執行此操作", PROVIDER_DISABLED: "此供應商已停用，請改選或到設定頁啟用", PROVIDER_CONTROLS_UNAVAILABLE: "無法讀取供應商設定，雲端暫停；請到設定頁重新儲存", LOCAL_UNAVAILABLE: LOCAL_UNAVAILABLE_TEXT };
const OUTCOME_UNKNOWN = CODE_MESSAGES.REQUEST_OUTCOME_UNKNOWN;
// 串流 error 事件沒有 HTTP 狀態可對照；與上方狀態文案同字。
const STREAM_CODE_MESSAGES: Record<string, string> = { PROVIDER_ERROR: "供應商目前無法回答，請稍後重試", VAULT_UNAVAILABLE: "金鑰庫目前無法使用，請稍後重試", KEY_NOT_CONFIGURED: "所選供應商尚未設定金鑰" };
export const codeText = (code: string) => CODE_MESSAGES[code] ?? STREAM_CODE_MESSAGES[code] ?? "請求未完成，請稍後重試";

async function failure(res: Response): Promise<ApiError> {
  const messages: Record<number, string> = {
    403: "請求來源未獲允許，請從本機介面操作", 404: "此功能尚未在 gateway 啟用",
    409: "所選供應商尚未設定金鑰", 415: "請求格式不受支援", 422: "輸入格式不符，請確認後重試",
    502: "供應商目前無法回答，請稍後重試", 503: "服務目前無法使用，請稍後重試",
  };
  let code: unknown;
  try { code = object(await res.json()).code; } catch { /* 不呈現無法解析的回應。 */ }
  if (code === "INSTRUCTIONS_NOT_SET") return new InstructionsNotSet("尚未設定自訂指示");
  if (typeof code === "string" && CODE_MESSAGES[code]) return new ApiError(CODE_MESSAGES[code]);
  return new ApiError(code === "VAULT_UNAVAILABLE" ? "金鑰庫目前無法使用，請稍後重試" : messages[res.status] ?? "請求未完成，請稍後重試");
}

// 固定端點，不接受使用者輸入 URL；錯誤本體與例外內容永不直接呈現。
export async function request(path: string, init?: RequestInit): Promise<unknown> {
  let res: Response;
  try {
    res = await fetch(path, { cache: "no-store", credentials: "same-origin", ...init });
  } catch {
    throw new ApiError("無法連線至 gateway，請確認服務已啟動");
  }
  if (!res.ok) throw await failure(res);
  if (res.status === 204) return null;
  try { return await res.json(); } catch { throw invalid(); }
}
export const jsonBody = (method: string, body: unknown): RequestInit => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
export const errorText = (error: unknown) => error instanceof ApiError ? error.message : "請求未完成，請稍後重試";

// 使用者按停止（AbortSignal）時拋出；不是錯誤，呼叫端轉為「已停止」。
export class StreamStopped extends Error {}
const aborted = (e: unknown) => e instanceof DOMException && e.name === "AbortError";

// streaming-replies D7：fetch＋ReadableStream 解析 SSE；200 之前的錯誤走 request 的文案。
// 嚴格：未知事件、非 JSON、終止事件後還有內容、終止前結束一律視為生成結果未知。回傳 done 的 data。
export async function streamRequest(path: string, init: RequestInit, onDelta: (text: string) => void): Promise<unknown> {
  let res: Response;
  try {
    res = await fetch(path, { cache: "no-store", credentials: "same-origin", ...init });
  } catch (e) {
    if (aborted(e)) throw new StreamStopped();
    throw new ApiError("無法連線至 gateway，請確認服務已啟動");
  }
  if (!res.ok) throw await failure(res);
  if (!res.body || !(res.headers.get("content-type") ?? "").startsWith("text/event-stream")) throw invalid();
  const unknown = () => new ApiError(OUTCOME_UNKNOWN);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  // 以物件持有：閉包內賦值時 TypeScript 不會把外層變數窄化為 null。
  const state: { terminal: { done: unknown } | { error: string } | null } = { terminal: null };
  const handle = (block: string) => {
    if (state.terminal) throw unknown();
    const lines = block.split("\n");
    if (lines.length !== 2 || !lines[0].startsWith("event: ") || !lines[1].startsWith("data: ")) throw unknown();
    let data: unknown;
    try { data = JSON.parse(lines[1].slice(6)); } catch { throw unknown(); }
    const name = lines[0].slice(7);
    if (name === "delta") {
      const text = (data as { text?: unknown } | null)?.text;
      if (typeof text !== "string" || !text) throw unknown();
      onDelta(text);
    } else if (name === "done") state.terminal = { done: data };
    else if (name === "error") {
      const code = (data as { code?: unknown } | null)?.code;
      state.terminal = { error: typeof code === "string" ? code : "" };
    } else throw unknown();
  };
  try {
    for (;;) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      let cut: number;
      while ((cut = buffer.indexOf("\n\n")) >= 0) {
        handle(buffer.slice(0, cut));
        buffer = buffer.slice(cut + 2);
      }
      if (done) break;
    }
  } catch (e) {
    if (aborted(e) || init.signal?.aborted) throw new StreamStopped();
    if (e instanceof ApiError) throw e;
    throw unknown();
  }
  const terminal = state.terminal;
  if (buffer !== "" || !terminal) throw unknown();
  if ("error" in terminal) throw new ApiError(codeText(terminal.error));
  return terminal.done;
}
