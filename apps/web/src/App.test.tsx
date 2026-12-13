import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "./App";
import { renderChat } from "./renderChat";
import { openStream, sseResponse, streamed, type Event } from "./streamTestUtils";

test("主選單依序為會話、臨時對話、設定，進站預設會話，可切換到設定頁（M-187）", async () => {
  render(<App />);
  const menu = screen.getByRole("navigation", { name: "主選單" });
  expect(within(menu).getAllByRole("button").map((b) => b.textContent)).toEqual(["會話", "臨時對話", "設定"]);
  expect(screen.getByRole("heading", { level: 1, name: "會話" })).toBeInTheDocument();
  expect(within(menu).getByRole("button", { name: "會話" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.queryByRole("button", { name: "對話" })).not.toBeInTheDocument();
  await userEvent.click(within(menu).getByRole("button", { name: "臨時對話" }));
  expect(screen.getByRole("heading", { level: 1, name: "臨時對話" })).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "設定" }));
  expect(screen.getByRole("heading", { name: "設定" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "設定" })).toHaveAttribute("aria-pressed", "true");
});

test("品牌併入頂部選單列，無獨立頁首列（unified-soft-ui 決策 4，M-194）", () => {
  const { container } = render(<App />);
  const menu = screen.getByRole("navigation", { name: "主選單" });
  expect(menu).toHaveTextContent("hybrid_agent");
  expect(menu).toHaveTextContent("本機優先");
  expect(container.querySelector("header")).toBeNull();
  expect(container.querySelector(".backdrop")).toHaveAttribute("aria-hidden", "true");
});

const key = "sk-" + "0".repeat(24);
const settings = { high_risk_action: "LOCAL", high_risk_action_source: "DEFAULT", classifier_model: "qwen3:14b" };
const keys = { keys: ["openai", "gemini", "anthropic"].map((provider) => ({ provider, configured: false, last4: null, updated_at: null })) };
const response = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const local = { answer: "本地回答內容", level: "SAFE", categories: ["NONE"], spans: [], reason_code: "CLEAN", route: "LOCAL", requested_provider: "ollama", sources: [] };

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => response(url === "/v1/settings" ? settings : url === "/v1/conversations" ? { conversations: [] } : keys)));
});
afterEach(() => vi.unstubAllGlobals());

async function openSettings() {
  await userEvent.click(screen.getByRole("button", { name: "設定" }));
  await userEvent.click(screen.getByRole("button", { name: "雲端" }));
  return screen.findByRole("group", { name: "OpenAI" });
}
async function send(message = "你好") {
  await userEvent.type(screen.getByRole("textbox", { name: "訊息" }), message);
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
}

test("顯示高危處置選項與唯讀分類模型", async () => {
  render(<App />);
  await userEvent.click(screen.getByRole("button", { name: "設定" }));
  expect(await screen.findByRole("radio", { name: "改由本機模型回答" })).toBeChecked();
  await userEvent.click(screen.getByRole("button", { name: "模型" }));
  expect(within(screen.getByRole("region", { name: "本機模型" })).getByText("qwen3:14b", { exact: true })).toBeVisible();
});

test.each([
  ["SAFE", ["NONE"], "LOCAL", "ollama", "安全", "本地模型"],
  ["SENSITIVE", ["PII"], "CLOUD_MASKED", "openai", "敏感", "遮罩後送雲端"],
  ["HIGH_RISK", ["CONTRACT"], "LOCAL", "openai", "高危", "高危降級・本地回答"],
  ["HIGH_RISK", [], "BLOCK", "ollama", "高危", "已拒絕"],
])("呈現 gateway 的 %s 與路由 %s", async (level, categories, route, requested_provider, badge, label) => {
  // 同一個 Response 本體只能讀一次；進站的會話列表讀取另回，依路徑回應。
  vi.mocked(fetch).mockImplementation(async (url) => url === "/v1/chat/stream" ? streamed(response({ ...local, level, categories, route, requested_provider, answer: route === "BLOCK" ? null : "回答", reason_code: route === "BLOCK" ? "PROMPT_INJECTION" : "CLEAN" })) : response({ conversations: [] }));
  await renderChat();
  await send();
  expect(await screen.findByText(label, { exact: true })).toBeInTheDocument();
  expect(screen.getByText(badge, { exact: true })).toBeInTheDocument();
  if (categories.includes("CONTRACT")) expect(screen.getByText("合約", { exact: true })).toBeInTheDocument();
  if (route === "BLOCK") expect(screen.getByText("偵測到提示詞注入", { exact: true })).toBeInTheDocument();
});

test("只送當則訊息、保留切頁紀錄，重新掛載清空", async () => {
  vi.mocked(fetch).mockImplementation(async (url) => url === "/v1/chat/stream" ? streamed(response(local)) : response(url === "/v1/settings" ? settings : keys));
  const view = await renderChat();
  await send("第一則");
  await screen.findByText(local.answer);
  await openSettings();
  await userEvent.click(screen.getByRole("button", { name: "臨時對話" }));
  // 卡片上的唯讀原文可見；「編輯風險」彈窗（hidden 保留掛載）內另有一份。
  expect(screen.getAllByText("第一則")[0]).toBeVisible();
  await send("第二則");
  const calls = vi.mocked(fetch).mock.calls.filter(([url]) => url === "/v1/chat/stream");
  expect(calls).toHaveLength(2);
  expect(JSON.parse(calls[1][1]!.body as string)).toEqual({ message: "第二則", target: { provider: "ollama", model: "qwen3:4b" } });
  expect(localStorage.length).toBe(0);
  expect(sessionStorage.length).toBe(0);
  view.unmount();
  await renderChat();
  expect(screen.queryByText("第一則")).not.toBeInTheDocument();
});

test("片段使用 Unicode 碼位並合併重疊位置，回答當純文字呈現", async () => {
  vi.mocked(fetch).mockImplementation(async (url) => url === "/v1/chat/stream" ? streamed(response({ ...local, answer: "<img src=x onerror=alert(1)>", spans: [{ start: 1, end: 4, type: "EMAIL" }, { start: 2, end: 3, type: "PASSWORD" }] })) : response({ conversations: [] }));
  const { container } = await renderChat();
  await send("😀abc尾");
  await screen.findByText("<img src=x onerror=alert(1)>");
  expect(container.querySelector(".hl-mask")).toHaveTextContent("abc");
  expect(container.querySelector("img")).toBeNull();
});

test("送出中不可連點重送", async () => {
  let resolve!: (r: Response) => void;
  vi.mocked(fetch).mockImplementation(() => new Promise((r) => { resolve = r; }));
  await renderChat();
  await send();
  expect(screen.getByRole("button", { name: "處理中…" })).toBeDisabled();
  // 進站多一次會話列表讀取；只數 /v1/chat/stream。
  expect(vi.mocked(fetch).mock.calls.filter(([url]) => url === "/v1/chat/stream")).toHaveLength(1);
  await act(async () => resolve(await streamed(response(local))));
});

test.each([200, 503])("金鑰等待中立即清空且 %s 後不恢復，不回顯錯誤原文", async (status) => {
  render(<App />);
  const group = await openSettings();
  let resolve!: (r: Response) => void;
  vi.mocked(fetch).mockImplementationOnce(() => new Promise((r) => { resolve = r; }));
  const input = within(group).getByLabelText("OpenAI API 金鑰");
  await userEvent.type(input, key);
  await userEvent.click(within(group).getByRole("button", { name: "儲存金鑰" }));
  expect(input).toHaveValue("");
  expect(fetch).toHaveBeenLastCalledWith("/v1/keys/openai", expect.objectContaining({ method: "PUT", body: JSON.stringify({ api_key: key }) }));
  await act(async () => resolve(response(status === 200 ? { provider: "openai", configured: true, last4: "0000", updated_at: null } : { code: "VAULT_UNAVAILABLE", message: key }, status)));
  expect(input).toHaveValue("");
  expect(document.body.innerHTML).not.toContain(key);
  if (status === 200) expect(within(group).getByText("已設定・末四碼 0000")).toBeInTheDocument();
  else expect(within(group).getByRole("alert")).toHaveTextContent("金鑰庫目前無法使用");
});

test("畸形末四碼不得回顯金鑰；可刪除已設定金鑰", async () => {
  vi.mocked(fetch).mockImplementation(async (url) => response(url === "/v1/settings" ? settings : { keys: keys.keys.map((k) => k.provider === "openai" ? { ...k, configured: true, last4: key } : k) }));
  render(<App />);
  await userEvent.click(screen.getByRole("button", { name: "設定" }));
  await userEvent.click(screen.getByRole("button", { name: "雲端" }));
  expect(await within(screen.getByRole("region", { name: "供應商金鑰" })).findByText("回應格式不符契約，請稍後重試")).toBeInTheDocument();
  expect(document.body.innerHTML).not.toContain(key);
  vi.mocked(fetch).mockImplementation(async (url) => response(url === "/v1/settings" ? settings : { keys: keys.keys.map((k) => k.provider === "openai" ? { ...k, configured: true, last4: "0000" } : k) }));
  await userEvent.click(screen.getByRole("button", { name: "重新載入金鑰狀態" }));
  const group = await screen.findByRole("group", { name: "OpenAI" });
  await within(group).findByText("已設定・末四碼 0000");
  vi.mocked(fetch).mockResolvedValueOnce(new Response(null, { status: 204 }));
  await userEvent.click(within(group).getByRole("button", { name: "刪除金鑰" }));
  expect(await within(group).findByText("未設定")).toBeInTheDocument();
});

test("非 JSON 與連線失敗顯示固定錯誤，不假裝已判定", async () => {
  await renderChat();
  vi.mocked(fetch).mockResolvedValueOnce(new Response("私密錯誤", { status: 404 }));
  await send();
  expect(await screen.findByRole("alert")).toHaveTextContent("此功能尚未在 gateway 啟用");
  expect(screen.queryByText("安全", { exact: true })).not.toBeInTheDocument();
  expect(screen.queryByText("私密錯誤")).not.toBeInTheDocument();
  vi.mocked(fetch).mockRejectedValueOnce(new Error(key));
  await send("重試");
  expect(await screen.findByText("無法連線至 gateway，請確認服務已啟動")).toHaveAttribute("role", "alert");
  expect(document.body.innerHTML).not.toContain(key);
});

test("拒絕違反契約的路由，保留訊息但不顯示安全徽章", async () => {
  await renderChat();
  vi.mocked(fetch).mockResolvedValueOnce(response({ ...local, level: "HIGH_RISK", route: "CLOUD", requested_provider: "openai" }));
  await send();
  expect(await screen.findByRole("alert")).toHaveTextContent("回應格式不符契約");
  expect(screen.queryByText("送雲端", { exact: true })).not.toBeInTheDocument();
});

test("金鑰欄位切頁即清空，未知回應欄位不進 DOM", async () => {
  vi.mocked(fetch).mockImplementation(async (url) => response(url === "/v1/settings" ? settings : { ...keys, api_key: key }));
  render(<App />);
  const group = await openSettings();
  await userEvent.type(within(group).getByLabelText("OpenAI API 金鑰"), key);
  await userEvent.click(screen.getByRole("button", { name: "臨時對話" }));
  await openSettings();
  expect(screen.getByLabelText("OpenAI API 金鑰")).toHaveValue("");
  expect(document.body.innerHTML).not.toContain(key);
});

test("拒絕把金鑰全文塞入更新時間的回應", async () => {
  render(<App />);
  const group = await openSettings();
  const input = within(group).getByLabelText("OpenAI API 金鑰");
  vi.mocked(fetch).mockResolvedValueOnce(response({ provider: "openai", configured: true, last4: "0000", updated_at: key }));
  await userEvent.type(input, key);
  await userEvent.click(within(group).getByRole("button", { name: "儲存金鑰" }));
  expect(await within(group).findByRole("alert")).toHaveTextContent("回應格式不符契約");
  expect(input).toHaveValue("");
  expect(document.body.innerHTML).not.toContain(key);
});

// streaming-replies D7：臨時對話逐段顯示與停止
const cloudDone = { ...local, answer: "第一段第二段", route: "LOCAL" };
function streamFetch(make: (init?: RequestInit) => Response | Promise<Response>) {
  vi.mocked(fetch).mockImplementation(async (url, init) => url === "/v1/chat/stream" ? make(init) : url === "/v1/settings" ? response(settings) : response({ conversations: [] }));
}

test("逐段顯示草稿，done 到達以權威結果取代並隱藏等待計時", async () => {
  let release!: () => void;
  const hold = new Promise<void>((r) => { release = r; });
  const events: Event[] = [["delta", { text: "第一段" }], ["delta", { text: "第二段" }], ["done", cloudDone]];
  const first = "event: delta\ndata: {\"text\":\"第一段\"}\n\n";
  streamFetch(() => sseResponse(events, [new TextEncoder().encode(first).length], hold));
  await renderChat();
  await send();
  expect(await screen.findByText("第一段")).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("生成中");
  expect(screen.queryByText(/正在等待 gateway/)).not.toBeInTheDocument();
  await act(async () => release());
  expect(await screen.findByText("第一段第二段")).toBeInTheDocument();
  expect(screen.queryByText("生成中")).not.toBeInTheDocument();
  expect(vi.mocked(fetch).mock.calls.filter(([url]) => url === "/v1/chat")).toHaveLength(0);
});

test("停止鈕中斷請求，草稿轉為已停止項目", async () => {
  let signal: AbortSignal | null | undefined;
  streamFetch((init) => { signal = init?.signal; return openStream([["delta", { text: "已顯示的部分" }]], signal); });
  await renderChat();
  await send();
  await screen.findByText("已顯示的部分");
  await userEvent.click(screen.getByRole("button", { name: "停止生成" }));
  expect(signal?.aborted).toBe(true);
  expect(await screen.findByText("已停止生成")).toBeInTheDocument();
  expect(screen.getByText("已顯示的部分")).toBeInTheDocument();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "停止生成" })).not.toBeInTheDocument();
});

test("error 事件丟棄草稿並顯示錯誤", async () => {
  streamFetch(() => sseResponse([["delta", { text: "半截草稿" }], ["error", { code: "PROVIDER_ERROR" }]]));
  await renderChat();
  await send();
  expect(await screen.findByRole("alert")).toHaveTextContent("供應商目前無法回答，請稍後重試");
  expect(screen.queryByText("半截草稿")).not.toBeInTheDocument();
});

test("done 帶 stopped=true 時標示已停止生成", async () => {
  streamFetch(() => sseResponse([["delta", { text: "部分" }], ["done", { ...cloudDone, answer: "部分", stopped: true }]]));
  await renderChat();
  await send();
  expect(await screen.findByText("已停止生成")).toBeInTheDocument();
});
