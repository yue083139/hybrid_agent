import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "./App";
import { resetClassifierModel } from "./localModel";
import { renderChat } from "./renderChat";

// test-setup 預設以固定 qwen3:4b 替身取代讀取點；本檔驗真實讀取（workspace-sidebars 決策 3，M-182）。
vi.unmock("./localModel");

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const settings = (model: string) => ({ high_risk_action: "LOCAL", high_risk_action_source: "DEFAULT", classifier_model: model });
const cid = "00000000-0000-4000-8000-000000000001";
const newId = "00000000-0000-4000-8000-000000000009";
const local = { answer: "合成回答", level: "SAFE", categories: [], spans: [], reason_code: "CLEAN", route: "LOCAL", requested_provider: "ollama", sources: [] };
const models = (provider: string) => ({ provider, models: [{ id: `${provider}-m`, tier: "primary", supported_reasoning_efforts: [], default_reasoning_effort: null }] });
type Row = { id: string; title: string; target: { provider: string; model: string; reasoning_effort: null }; revision: number; created_at: string; updated_at: string; pending_request_id: null; turns: unknown[] };
const conversation = (id: string, model: string): Row => ({ id, title: id === cid ? "既有會話" : "新對話", target: { provider: "ollama", model, reasoning_effort: null }, revision: 0, created_at: "2026-12-09T00:00:00Z", updated_at: "2026-12-09T00:00:00Z", pending_request_id: null, turns: [] });

let settingsReply: () => Promise<Response>;
let rows: Row[];
beforeEach(() => {
  resetClassifierModel();
  rows = [conversation(cid, "qwen3:4b")];
  settingsReply = async () => json(settings("qwen3:1.7b"));
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    if (url === "/v1/settings") return settingsReply();
    if (url === "/v1/chat") return json(local);
    const match = /^\/v1\/providers\/(\w+)\/models$/.exec(url);
    if (match) return json(models(match[1]));
    if (url === "/v1/conversations" && method === "POST") {
      const body = JSON.parse(String(init!.body));
      const row = { ...conversation(newId, body.target.model), target: { ...body.target, reasoning_effort: null } };
      rows.push(row);
      return json(row, 201);
    }
    if (url === "/v1/conversations") return json({ conversations: rows.map(({ turns: _turns, ...summary }) => { void _turns; return summary; }) });
    const row = rows.find((r) => url.startsWith(`/v1/conversations/${r.id}`));
    if (row && url.endsWith("/chat")) {
      const body = JSON.parse(String(init!.body));
      const turn = { request_id: body.request_id, message: body.message, target: body.target, marks: [], status: "completed", result: local, context: { included_turns: 0, omitted_turns: 0, input_characters: 4 }, error_code: null, created_at: "2026-12-09T00:00:01Z" };
      row.turns.push(turn); row.revision += 1;
      return json({ conversation_id: row.id, revision: row.revision, turn });
    }
    if (row) return json(row);
    return json({ keys: [] });
  }));
});
afterEach(() => vi.unstubAllGlobals());

const settingsCalls = () => vi.mocked(fetch).mock.calls.filter(([url, init]) => url === "/v1/settings" && !init?.method).length;
const chatBodies = () => vi.mocked(fetch).mock.calls.filter(([url]) => String(url).endsWith("/chat")).map(([, init]) => JSON.parse(String(init!.body)));

test("classifier_model 為 qwen3:1.7b 時臨時對話本地預設送 qwen3:1.7b", async () => {
  await renderChat();
  await waitFor(() => expect(screen.getByRole("combobox", { name: "模型 ID" })).toHaveValue("qwen3:1.7b"));
  await userEvent.type(screen.getByRole("textbox", { name: "訊息" }), "合成問題");
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  await screen.findByText("合成回答");
  expect(chatBodies()).toEqual([{ message: "合成問題", target: { provider: "ollama", model: "qwen3:1.7b" } }]);
});

test("設定回應前本地送出與新增會話停用；回應後啟用", async () => {
  let release!: (r: Response) => void;
  settingsReply = () => new Promise((r) => { release = r; });
  render(<App />);
  expect(await screen.findByRole("button", { name: "新增會話" })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "臨時對話" }));
  await userEvent.type(screen.getByRole("textbox", { name: "訊息" }), "合成問題");
  expect(screen.getByRole("button", { name: "送出訊息" })).toBeDisabled();
  await act(async () => release(json(settings("qwen3:1.7b"))));
  expect(screen.getByRole("button", { name: "送出訊息" })).toBeEnabled();
  await userEvent.click(screen.getByRole("button", { name: "會話" }));
  expect(await screen.findByRole("button", { name: "新增會話" })).toBeEnabled();
});

test("對話頁已手改模型 ID，設定晚到也不覆蓋", async () => {
  let release!: (r: Response) => void;
  settingsReply = () => new Promise((r) => { release = r; });
  await renderChat();
  const input = screen.getByRole("combobox", { name: "模型 ID" });
  await userEvent.selectOptions(input, "qwen3:1.7b");
  await act(async () => release(json(settings("qwen3:4b"))));
  expect(input).toHaveValue("qwen3:1.7b");
  await userEvent.type(screen.getByRole("textbox", { name: "訊息" }), "合成問題");
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  await screen.findByText("合成回答");
  expect(chatBodies()[0].target).toEqual({ provider: "ollama", model: "qwen3:1.7b" });
});

test("任一頁切回 Ollama 用 classifier_model", async () => {
  render(<App />);
  const provider = await screen.findByRole("combobox", { name: "會話供應商" });
  await waitFor(() => expect(screen.getByRole("combobox", { name: "會話模型 ID" })).toHaveValue("qwen3:4b"));
  await userEvent.selectOptions(provider, "openai");
  await userEvent.selectOptions(screen.getByRole("combobox", { name: "會話供應商" }), "ollama");
  expect(screen.getByRole("combobox", { name: "會話模型 ID" })).toHaveValue("qwen3:1.7b");
  await userEvent.click(screen.getByRole("button", { name: "臨時對話" }));
  const input = await screen.findByRole("combobox", { name: "模型 ID" });
  await waitFor(() => expect(input).toHaveValue("qwen3:1.7b"));
  await userEvent.selectOptions(input, "qwen3:4b");
  await userEvent.selectOptions(screen.getByRole("combobox", { name: "供應商" }), "openai");
  await userEvent.selectOptions(screen.getByRole("combobox", { name: "供應商" }), "ollama");
  expect(screen.getByRole("combobox", { name: "模型 ID" })).toHaveValue("qwen3:1.7b");
});

test("新建會話用 classifier_model，已存會話照伺服器值送出", async () => {
  render(<App />);
  await waitFor(() => expect(screen.getByRole("combobox", { name: "會話模型 ID" })).toHaveValue("qwen3:4b"));
  await userEvent.type(screen.getByRole("textbox", { name: "會話訊息" }), "舊會話問題");
  await userEvent.click(screen.getByRole("button", { name: "送出會話訊息" }));
  await waitFor(() => expect(chatBodies()).toHaveLength(1));
  expect(chatBodies()[0].target).toEqual({ provider: "ollama", model: "qwen3:4b", reasoning_effort: null });
  await userEvent.click(await screen.findByRole("button", { name: "新增會話" }));
  const created = vi.mocked(fetch).mock.calls.find(([url, init]) => url === "/v1/conversations" && init?.method === "POST")!;
  expect(JSON.parse(String(created[1]!.body))).toEqual({ target: { provider: "ollama", model: "qwen3:1.7b" } });
  await waitFor(() => expect(screen.getByRole("combobox", { name: "會話模型 ID" })).toHaveValue("qwen3:1.7b"));
});

test("讀取失敗回退 qwen3:4b、送出不受阻，且不自動重試", async () => {
  settingsReply = async () => json({ code: "INTERNAL" }, 500);
  render(<App />);
  expect(await screen.findByRole("button", { name: "新增會話" })).toBeEnabled();
  await userEvent.click(screen.getByRole("button", { name: "臨時對話" }));
  expect(screen.getByRole("combobox", { name: "模型 ID" })).toHaveValue("qwen3:4b");
  await userEvent.type(screen.getByRole("textbox", { name: "訊息" }), "合成問題");
  await userEvent.click(screen.getByRole("button", { name: "送出訊息" }));
  await screen.findByText("合成回答");
  expect(chatBodies()[0].target).toEqual({ provider: "ollama", model: "qwen3:4b" });
  await userEvent.click(screen.getByRole("button", { name: "會話" }));
  await userEvent.click(screen.getByRole("button", { name: "臨時對話" }));
  expect(settingsCalls()).toBe(1);
});

test("預設模型的讀取整頁只請求一次（兩頁共用、切頁不重讀）", async () => {
  render(<App />);
  await screen.findByRole("combobox", { name: "會話供應商" });
  await userEvent.click(screen.getByRole("button", { name: "臨時對話" }));
  await waitFor(() => expect(screen.getByRole("combobox", { name: "模型 ID" })).toHaveValue("qwen3:1.7b"));
  await userEvent.click(screen.getByRole("button", { name: "會話" }));
  await screen.findByRole("combobox", { name: "會話供應商" });
  await userEvent.click(screen.getByRole("button", { name: "臨時對話" }));
  expect(settingsCalls()).toBe(1);
  expect(within(screen.getByRole("complementary", { name: "對話設定" })).getByRole("combobox", { name: "模型 ID" })).toHaveValue("qwen3:1.7b");
});
